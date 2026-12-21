import asyncio
import hashlib
import ipaddress
import json
import logging
import re
import socket
import time
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

import httpx
import pandas as pd
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from sqlalchemy import Column, Float, Integer, MetaData, String, Table, create_engine, select
from starlette.middleware.trustedhost import TrustedHostMiddleware

ORIGIN = 'http://127.0.0.1:3333'
MAX = 1024 * 1024
transport = None
logging.getLogger('httpx').setLevel(logging.WARNING)
logging.getLogger('httpcore').setLevel(logging.WARNING)
engine = create_engine(f"sqlite:///{Path(__file__).with_name('studio.db')}")
meta = MetaData()
runs = Table('runs', meta, Column('id', Integer, primary_key=True),
             Column('time', String), Column('method', String), Column('endpoint', String),
             Column('status', Integer), Column('ms', Float), Column('size', Integer))


@asynccontextmanager
async def lifespan(app):
    meta.create_all(engine)
    yield


app = FastAPI(lifespan=lifespan, openapi_url=None)
app.add_middleware(CORSMiddleware, allow_origins=[ORIGIN], allow_methods=['GET','POST'],
                   allow_headers=['Content-Type'])


@app.middleware('http')
async def local(request: Request, call_next):
    if request.headers.get('origin') != ORIGIN:
        return Response(status_code=403)
    if request.method == 'POST':
        length = request.headers.get('content-length','')
        if not length.isdecimal() or len(length)>8 or int(length)>MAX:
            return Response(status_code=413)
    return await call_next(request)


app.add_middleware(TrustedHostMiddleware, allowed_hosts=['127.0.0.1'])


class Draft(BaseModel):
    method: Literal['GET','POST','PUT','PATCH','DELETE','HEAD','OPTIONS'] = 'GET'
    url: str = Field(max_length=8192)
    headers: list[tuple[str,str]] = Field(default_factory=list, max_length=100)
    body: str = ''
    status: int | None = None
    limit: float | None = Field(None, ge=0, allow_inf_nan=False)
    path: str = ''
    expected: str = ''


def require(valid, message='Only public HTTP(S) URLs on standard ports are allowed'):
    if not valid:
        raise HTTPException(400, message)


async def resolve(host, port):
    records = await asyncio.get_running_loop().getaddrinfo(host, port, type=socket.SOCK_STREAM)
    return [record[4][0] for record in records]


def public(address):
    ip = ipaddress.ip_address(address)
    return (ip.is_global and not ip.is_reserved and not ip.is_multicast
            and (ip.version == 4 or (ip in ipaddress.ip_network('2000::/3')
                 and not ip.sixtofour and not ip.teredo)))


def prepare(d):
    require(not re.search(r'[\s\\#]', d.url))
    try:
        url = httpx.URL(d.url)
        host = url.raw_host.decode()
        require(url.scheme in ('http','https') and host and not url.userinfo
                and url.port is None and '%' not in host and len(host)<=253)
        try:
            ipaddress.ip_address(host)
        except ValueError:
            require('.' in host and all(re.fullmatch(r'[a-z0-9-]{1,63}', x) for x in host.split('.')))
        else:
            require(public(host))
        headers = httpx.Headers()
        for key, value in d.headers:
            name = key.lower()
            require(re.fullmatch('[a-zA-Z0-9_-]+', key) and re.fullmatch('[ -~]*', value)
                    and name not in {'host','content-length','transfer-encoding','connection',
                                     'upgrade','te','trailer','expect','accept-encoding'}
                    and not name.startswith('proxy-'), 'Invalid or restricted header')
            headers[key] = value.strip()
        headers['accept-encoding'] = 'identity'
        headers['host'] = url.netloc.decode()
        if d.body:
            json.loads(d.body, parse_constant=reject)
            headers.setdefault('content-type','application/json')
        if d.path:
            json.loads(d.expected, parse_constant=reject)
        return url, host, headers
    except (httpx.InvalidURL, ValueError, RecursionError):
        raise HTTPException(400,'Check URL, JSON body and expected JSON value') from None


def reject(value):
    raise ValueError


async def execute(d, url, host, headers):
    addresses = await resolve(host, 443 if url.scheme=='https' else 80)
    require(addresses and all(public(ip) for ip in addresses))
    # One client per send keeps pooled connections and cookies isolated.
    async with httpx.AsyncClient(transport=transport, trust_env=False, timeout=10,
                                 follow_redirects=False) as client:
        async with client.stream(d.method, url.copy_with(host=addresses[0]),
                                 headers=headers, content=d.body.encode(),
                                 extensions={'sni_hostname':host}) as res:
            if res.headers.get('content-encoding','identity').lower() != 'identity':
                raise ValueError
            raw = bytearray()
            async for chunk in res.aiter_bytes():
                if len(raw)+len(chunk)>MAX:
                    raise ValueError
                raw.extend(chunk)
            return dict(status=res.status_code, headers=res.headers.multi_items(),
                        size=len(raw), body=raw.decode(errors='replace'))


def assertions(d, result):
    checks = {}
    if d.status is not None:
        checks['Status'] = result['status']==d.status
    if d.limit is not None:
        checks['Time'] = result['status']>0 and result['ms']<=d.limit
    if d.path:
        try:
            item = json.loads(result['body'], parse_constant=reject)
            for key in d.path.split('.'):
                if isinstance(item, list):
                    if not re.fullmatch('[0-9]+', key):
                        raise ValueError
                    item = item[int(key)]
                else:
                    item = item[key]
            checks['JSON'] = json.dumps(item,sort_keys=True)==json.dumps(json.loads(d.expected),sort_keys=True)
        except (ValueError, KeyError, IndexError, TypeError, RecursionError):
            checks['JSON'] = False
    return checks


@app.post('/send')
async def send(d: Draft):
    url, host, headers = prepare(d)
    start = time.perf_counter()
    try:
        async with asyncio.timeout(15):
            result = await execute(d,url,host,headers)
    except (httpx.HTTPError, OSError, ValueError, httpx.InvalidURL) as exc:
        # HTTPX wraps socket failures. Never log exception text or URLs.
        cause = exc
        while cause.__cause__ or cause.__context__:
            cause = cause.__cause__ or cause.__context__
        logging.getLogger(__name__).warning(
            'Outbound request failed: %s caused by %s (errno=%s)',
            type(exc).__name__, type(cause).__name__, getattr(cause, 'errno', None))
        message = 'Request failed. Check DNS, connection and TLS.'
        if isinstance(exc,(TimeoutError,httpx.TimeoutException)):
            message = 'Request timed out'
        elif isinstance(cause, PermissionError):
            message = ('Outbound network access denied. Check the backend sandbox '
                       'or firewall and run the server from a network-enabled terminal.')
        elif isinstance(exc, ValueError):
            message = 'Response exceeds 1 MiB or uses unsupported compression'
        result = dict(status=0, size=0, body='', headers=[], error=message)
    result['ms'] = round((time.perf_counter()-start)*1000,2)
    result['checks'] = assertions(d,result)
    path = url.raw_path.split(b'?')[0]
    endpoint = f"{url.scheme}://{url.netloc.decode()}"
    if path != b'/':
        endpoint += '/~'+hashlib.sha256(path).hexdigest()[:12]
    with engine.begin() as db:
        db.execute(runs.insert().values(time=datetime.now(timezone.utc).isoformat(),
                   method=d.method, endpoint=endpoint, status=result['status'],
                   ms=result['ms'], size=result['size']))
    return result


@app.get('/history')
def history():
    with engine.connect() as db:
        return [dict(row) for row in db.execute(select(runs).order_by(runs.c.id.desc()).limit(100)).mappings()]


@app.get('/history.csv')
@app.get('/analytics')
def analytics(request: Request):
    df = pd.read_sql(select(runs).order_by(runs.c.id),engine)
    if request.url.path.endswith('.csv'):
        return Response(df.to_csv(index=False), media_type='text/csv')
    if df.empty:
        return {'total':0}
    success = round(float(df.status.between(200,299).mean()*100),2)
    slow = df.groupby(['method','endpoint'],as_index=False).ms.mean().nlargest(10,'ms')
    return dict(total=len(df),success=success,failure=round(100-success,2),
                average=round(float(df.ms.mean()),2),median=round(float(df.ms.median()),2),
                codes=df.status.value_counts().to_dict(),slow=slow.round(2).to_dict('records'),
                trend=df[['time','ms']].tail(60).to_dict('records'))
