import httpx
import pytest


import studio as s


@pytest.mark.parametrize('url', ['file:///etc', 'http://user:pw@example.org',
    'http://localhost', 'http://[::1]', 'http://127.0.0.1', 'http://169.254.169.254',
    'http://10.1.1.1', 'https://example.org:22', 'http://[::ffff:127.0.0.1]'])
def test_block(client, url):
    assert client.post('/send', json={'url': url}).status_code == 400


def test_boundary(client, monkeypatch):
    assert client.get('/history', headers={'origin':'https://evil.com'}).status_code == 403
    assert client.get('/history', headers={'host':'evil.com'}).status_code == 400
    async def mixed(*args):
        return ['8.8.8.8','192.168.1.1']
    monkeypatch.setattr(s, 'resolve', mixed)
    assert client.post('/send', json={'url':'https://example.org'}).status_code == 400


def test_execution(client, monkeypatch):
    seen = []
    def handler(req):
        seen.append(req)
        assert req.url.host == '93.184.216.34'
        assert req.headers['host'] == req.extensions['sni_hostname'] == 'example.org'
        assert req.headers['authorization'] == 'secret'
        assert req.content == b'{"secret":1}'
        if len(seen)==1:
            return httpx.Response(201, json={'items':[True]})
        return httpx.Response(302, headers={'location':'http://localhost'})
    monkeypatch.setattr(s,'transport',httpx.MockTransport(handler))
    payload = dict(method='POST', url='https://example.org/secret?key=secret',
                   headers=[['Authorization','secret']], body='{"secret":1}',
                   status=201, limit=5000, path='items.0', expected='true')
    assert client.get('/analytics').json()['total']==0
    data = client.post('/send',json=payload).json()
    assert data['size'] and list(data['checks'].values()) == [True]*3
    assert client.post('/send',json=payload).json()['status']==302
    assert len(seen)==2
    history = client.get('/history')
    assert len(history.json())==2 and 'secret' not in history.text
    stats = client.get('/analytics').json()
    assert stats['success']==50 and stats['failure']==50
    assert stats['average']==stats['median']
    assert stats['codes']=={'201':1,'302':1} and stats['slow'][0]['ms'] >= stats['average']
    assert len(stats['trend'])==2
    csv = client.get('/history.csv').text
    assert 'secret' not in csv and '201' in csv


def test_limits(client, monkeypatch):
    def handler(req):
        return httpx.Response(200,content=b'x'*(s.MAX+1))
    monkeypatch.setattr(s,'transport',httpx.MockTransport(handler))
    url='https://example.org'
    assert client.post('/send',json=dict(url=url,body='{')).status_code==400
    assert client.post('/send',json=dict(url=url,headers=[['Host','bad']])).status_code==400
    assert client.post('/send',json=dict(url=url)).json()['error']
    assert client.get('/analytics').json()['failure']==100


def test_json_array_positions_are_zero_based():
    result = {'body': '{"items":[10,20]}'}
    d = s.Draft(url='https://example.org', path='items.-1', expected='20')
    assert not s.assertions(d, result)['JSON']
    d.path = 'items.1'
    assert s.assertions(d, result)['JSON']
