import pytest
from fastapi.testclient import TestClient

from server.app import app


@pytest.fixture
def client():
    return TestClient(app)


def test_health_ok(client):
    assert client.get("/api/health").json() == {"ok": True}
