import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from server.app import app
from server.schemas import AnalysisResult, ChordSegment, Status


@pytest.fixture
def client():
    return TestClient(app)


def test_health_ok(client):
    assert client.get("/api/health").json() == {"ok": True}


def test_schemas_forbid_extra_fields():
    with pytest.raises(ValidationError):
        ChordSegment(start=0.0, end=2.0, chord="C", confidence=0.9, unexpected=1)
    with pytest.raises(ValidationError):
        AnalysisResult(segments=[], instrument="guitar", model="test", unexpected=1)


def test_status_values():
    assert [status.value for status in Status] == ["queued", "processing", "ready", "failed"]
