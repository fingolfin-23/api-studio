import httpx
import pytest
import studio as s


def test_network_denial_is_actionable_and_private(client, monkeypatch, caplog):
    def denied(request):
        try:
            raise PermissionError(13, 'sensitive detail')
        except PermissionError as cause:
            raise OSError('All connection attempts failed') from cause

    def handler(request):
        try:
            denied(request)
        except OSError as cause:
            raise httpx.ConnectError(str(request.url)) from cause

    monkeypatch.setattr(s, 'transport', httpx.MockTransport(handler))
    result = client.post('/send', json={'url': 'https://example.org/?token=sensitive'}).json()
    assert result['status'] == 0 and 'sandbox' in result['error']
    assert 'PermissionError' in caplog.text
    assert 'sensitive' not in caplog.text + str(result) + client.get('/history').text
    assert client.get('/analytics').json()['failure'] == 100



@pytest.mark.parametrize('method', ['GET','POST','PUT','PATCH','DELETE','HEAD','OPTIONS'])
def test_methods_and_text(client, method, monkeypatch, caplog):
    def handler(request):
        assert request.method == method
        return httpx.Response(200, text='' if method=='HEAD' else '<p>test</p>')
    monkeypatch.setattr(s,'transport',httpx.MockTransport(handler))
    data = client.post('/send',json=dict(url='https://example.org/check?secret=hidden',
                       method=method,status=404,path='name',expected='null')).json()
    assert data['body'] == ('' if method=='HEAD' else '<p>test</p>')
    assert data['checks']=={'Status':False,'JSON':False}
    assert 'hidden' not in caplog.text


def test_timeout(client,monkeypatch):
    def handler(request):
        raise httpx.ReadTimeout('private detail')
    monkeypatch.setattr(s,'transport',httpx.MockTransport(handler))
    result=client.post('/send',json={'url':'https://example.org'}).json()
    assert result['error']=='Request timed out'
    assert client.get('/history').json()[0]['status']==0


def test_cors(client):
    good = client.options('/send',headers={'access-control-request-method':'POST'})
    assert good.headers['access-control-allow-origin']==s.ORIGIN
    assert client.post('/send', json={'url':'https://example.org'}, headers={'origin':'null'}).status_code==403


def test_statistics(client):
    with s.engine.begin() as db:
        db.execute(s.runs.insert(),[dict(method='GET',endpoint='https://example.org',
            status=code,ms=ms,time='2025-01-01',size=10) for code,ms in [(200,10),(201,20),(500,90)]])
    data=client.get('/analytics').json()
    assert (data['average'],data['median'],data['success'])==(40,20,66.67)
    assert data['slow'][0]['ms']==40
    assert [x['ms'] for x in data['trend']]==[10,20,90]
