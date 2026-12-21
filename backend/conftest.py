import pytest
import httpx
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
import studio as s


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(s, 'engine', create_engine(f"sqlite:///{tmp_path}/test.db"))

    async def resolve(host, port):
        return ['93.184.216.34']

    monkeypatch.setattr(s, 'resolve', resolve)

    def unexpected_request(request):
        pytest.fail('Unexpected outbound request. Provide a mock response for this test.')

    monkeypatch.setattr(s, 'transport', httpx.MockTransport(unexpected_request))
    try:
        with TestClient(s.app, base_url='http://127.0.0.1:8000',
                        headers={'Origin': s.ORIGIN}) as c:
            yield c
    finally:
        s.engine.dispose()
