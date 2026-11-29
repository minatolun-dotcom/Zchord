import inspect
import os
import re
from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np
import pytest
from fastapi import BackgroundTasks, HTTPException
from fastapi.testclient import TestClient
from pydantic import ValidationError

import server.cache as cache
import server.config as config
import server.ingest as ingest
from server.app import app, upload_song
from server.recognizer import FramePrediction
from server.schemas import AnalysisResult, ChordSegment, SearchResult, Status


@pytest.fixture(autouse=True)
def _isolated_data_dir(tmp_path, monkeypatch):
    """Keep API tests away from the real data/songs and analysis cache."""
    monkeypatch.setattr(config, "DATA_DIR", tmp_path / "songs")
    monkeypatch.setattr(ingest, "DATA_DIR", tmp_path / "songs")
    # Tests reuse the same tiny WAV bytes; a shared cache would make a
    # deliberately failing analysis succeed from an earlier test's entry.
    monkeypatch.setattr(cache, "CACHE_DIR", tmp_path / "cache")


@pytest.fixture
def client():
    return TestClient(app)


def _stub_analysis(monkeypatch, tmp_path):
    """Avoid real ffmpeg/librosa work while exercising the job lifecycle."""
    wav = tmp_path / "audio.wav"
    wav.write_bytes(b"WAV")
    monkeypatch.setattr(ingest, "download_youtube", lambda song_id, url: wav)
    monkeypatch.setattr(
        ingest, "save_upload", lambda song_id, filename, data: wav
    )
    monkeypatch.setattr(
        "server.recognizer.load_audio",
        lambda path: np.zeros(22050, dtype="float32"),
    )
    monkeypatch.setattr(
        "server.recognizer.compute_chroma",
        lambda audio: (
            np.tile(np.eye(12)[0], (2, 1)).T,
            np.arange(2) * 0.1,
        ),
    )
    monkeypatch.setattr(
        "server.recognizer.predict_chords",
        lambda path, *_args: [FramePrediction(time=0.0, symbol="C", confidence=0.9)],
    )
    monkeypatch.setattr("server.align.beat_grid", lambda path: [0.0])


def test_health_ok(client):
    assert client.get("/api/health").json() == {"ok": True}


def test_health_alias_ok(client):
    assert client.get("/health").json() == {"ok": True}


def test_schemas_forbid_extra_fields():
    with pytest.raises(ValidationError):
        ChordSegment(start=0.0, end=2.0, chord="C", confidence=0.9, unexpected=1)
    with pytest.raises(ValidationError):
        AnalysisResult(segments=[], instrument="guitar", model="test", unexpected=1)


def test_status_values():
    assert [status.value for status in Status] == ["queued", "processing", "ready", "failed"]


def test_upload_rejects_traversal_id(client):
    assert client.post("/api/songs/upload", data={"song_id": "../escape"}).status_code == 400


def test_failed_youtube_job_has_explicit_error(client, monkeypatch):
    monkeypatch.setattr(ingest, "download_youtube", lambda *a: (_ for _ in ()).throw(ingest.IngestError("nope")))
    song_id = "b" * 32
    r = client.post("/api/songs/youtube", json={"url": "https://www.youtube.com/watch?v=x", "song_id": song_id})
    assert r.status_code == 200
    # The job is returned before the background download, so the client can
    # navigate straight to the analyzing page. Polling reveals the failure.
    assert r.json()["status"] == "queued"
    detail = client.get("/api/songs/" + song_id).json()
    assert detail["status"] == "failed"
    assert detail["meta"]["error"]


def test_get_song_returns_polled_status(client, monkeypatch, tmp_path):
    _stub_analysis(monkeypatch, tmp_path)
    created = client.post(
        "/api/songs/youtube",
        json={"url": "https://youtu.be/abc", "song_id": "c" * 32},
    )
    assert created.status_code == 200
    assert client.get("/api/songs/" + "c" * 32).json()["status"] in {"queued", "processing", "ready", "failed"}


def test_upload_creates_job_and_writes_analysis(client, monkeypatch, tmp_path):
    _stub_analysis(monkeypatch, tmp_path)
    song_id = "a" * 32
    r = client.post(
        "/api/songs/upload",
        data={"song_id": song_id, "title": "My song"},
        files={"file": ("song.mp3", b"audio", "audio/mpeg")},
    )
    assert r.status_code == 200, r.text
    assert r.json()["id"] == song_id
    assert r.json()["title"] == "My song"
    assert r.json()["source"] == "upload"
    assert r.json()["status"] == "queued"  # returned before analysis finishes

    detail = client.get(f"/api/songs/{song_id}").json()
    assert detail["meta"]["status"] == "ready"
    assert detail["status"] == detail["meta"]["status"]  # top-level alias
    assert detail["analysis"]["segments"][0]["chord"] == "C"
    assert (config.DATA_DIR / song_id / "meta.json").exists()
    assert (config.DATA_DIR / song_id / "analysis.json").exists()


def test_song_id_is_generated_server_side(client, monkeypatch, tmp_path):
    _stub_analysis(monkeypatch, tmp_path)
    r = client.post("/api/songs/youtube", json={"url": "https://youtu.be/abc", "title": "YT"})
    assert r.status_code == 200, r.text
    assert re.fullmatch(r"[0-9a-f]{32}", r.json()["id"])
    assert r.json()["title"] == "YT"
    assert r.json()["source"] == "youtube"


def test_youtube_rejects_bad_url_and_bad_id(client):
    bad_url = client.post(
        "/api/songs/youtube",
        json={"url": "https://evil.example/watch?v=x", "song_id": "d" * 32},
    )
    assert bad_url.status_code == 400
    bad_id = client.post(
        "/api/songs/youtube",
        json={"url": "https://youtu.be/abc", "song_id": "../escape"},
    )
    assert bad_id.status_code == 400


def test_upload_rejects_bad_extension(client):
    r = client.post(
        "/api/songs/upload",
        files={"file": ("bad.exe", b"x", "application/octet-stream")},
    )
    assert r.status_code == 400


def test_get_unknown_song_returns_404(client):
    assert client.get("/api/songs/" + "e" * 32).status_code == 404


def test_patch_segments_saves_correction(client, monkeypatch, tmp_path):
    _stub_analysis(monkeypatch, tmp_path)
    song_id = "f" * 32
    created = client.post(
        "/api/songs/youtube",
        json={"url": "https://youtu.be/abc", "song_id": song_id},
    )
    assert created.status_code == 200
    r = client.patch(
        f"/api/songs/{song_id}/segments",
        json={"segments": [{"start": 0.0, "end": 2.0, "chord": "G", "confidence": 1.0}]},
    )
    assert r.status_code == 200, r.text
    assert r.json()["segments"][0]["chord"] == "G"
    assert r.json()["instrument"] == "guitar"
    assert r.json()["model"] == "baseline"
    assert client.get(f"/api/songs/{song_id}").json()["analysis"]["segments"][0]["chord"] == "G"


def test_patch_segments_accepts_bare_list(client, monkeypatch, tmp_path):
    _stub_analysis(monkeypatch, tmp_path)
    song_id = "0" * 32
    client.post("/api/songs/youtube", json={"url": "https://youtu.be/abc", "song_id": song_id})
    r = client.patch(
        f"/api/songs/{song_id}/segments",
        json=[{"start": 0.0, "end": 1.0, "chord": "Am", "confidence": 0.8}],
    )
    assert r.status_code == 200, r.text
    assert r.json()["segments"][0]["chord"] == "Am"


def test_patch_segments_rejects_invalid_segment(client, monkeypatch, tmp_path):
    _stub_analysis(monkeypatch, tmp_path)
    song_id = "9" * 32
    client.post("/api/songs/youtube", json={"url": "https://youtu.be/abc", "song_id": song_id})
    r = client.patch(
        f"/api/songs/{song_id}/segments",
        json={"segments": [{"start": 2.0, "end": 1.0, "chord": "G", "confidence": 1.0}]},
    )
    assert r.status_code == 400


def test_analysis_failure_marks_job_failed(client, monkeypatch, tmp_path):
    _stub_analysis(monkeypatch, tmp_path)
    monkeypatch.setattr(
        "server.recognizer.predict_chords",
        lambda path, *_args: (_ for _ in ()).throw(RuntimeError("model exploded")),
    )
    song_id = "1" * 32
    r = client.post(
        "/api/songs/youtube",
        json={"url": "https://youtu.be/abc", "song_id": song_id},
    )
    assert r.status_code == 200
    detail = client.get(f"/api/songs/{song_id}").json()
    assert detail["meta"]["status"] == "failed"
    assert "model exploded" in detail["meta"]["error"]
    assert detail["analysis"] is None


def test_failed_ingest_writes_no_analysis_file(client, monkeypatch):
    monkeypatch.setattr(ingest, "download_youtube", lambda *a: (_ for _ in ()).throw(ingest.IngestError("nope")))
    song_id = "2" * 32
    client.post(
        "/api/songs/youtube",
        json={"url": "https://youtu.be/abc", "song_id": song_id},
    )
    assert not (config.DATA_DIR / song_id / "analysis.json").exists()
    assert (config.DATA_DIR / song_id / "meta.json").is_file()


def test_youtube_search_route(client, monkeypatch):
    monkeypatch.setattr(
        ingest,
        "search_youtube",
        lambda q: [
            SearchResult(
                id="abc",
                title="Song",
                channel="Band",
                duration=1.0,
                thumbnail="",
                url="https://youtu.be/abc",
            )
        ],
    )
    r = client.get("/api/youtube/search", params={"q": " song "})
    assert r.status_code == 200, r.text
    assert r.json()[0]["id"] == "abc"


def test_youtube_search_failure_is_400(client, monkeypatch):
    monkeypatch.setattr(
        ingest,
        "search_youtube",
        lambda q: (_ for _ in ()).throw(ingest.IngestError("search down")),
    )
    r = client.get("/api/youtube/search", params={"q": "song"})
    assert r.status_code == 400


class _SizedSpool:
    """Spooled-file stub that reports a size without holding the bytes."""

    def __init__(self, size: int):
        self.size = size
        self.pos = 0
        self.read = Mock(side_effect=AssertionError("read before size validation"))

    def seek(self, offset: int, whence: int = os.SEEK_SET) -> int:
        if whence == os.SEEK_END:
            self.pos = self.size
        elif whence == os.SEEK_SET:
            self.pos = offset
        else:
            raise AssertionError(f"unexpected whence {whence}")
        return self.pos

    def tell(self) -> int:
        return self.pos


def test_upload_handler_is_not_a_coroutine():
    assert not inspect.iscoroutinefunction(upload_song)


def test_oversized_upload_rejected_before_reading_bytes():
    spool = _SizedSpool(config.MAX_UPLOAD_BYTES + 1)
    fake_file = SimpleNamespace(filename="song.mp3", file=spool)

    with pytest.raises(HTTPException) as exc:
        upload_song(
            background_tasks=BackgroundTasks(),
            file=fake_file,
            song_id="a" * 32,
            title=None,
        )

    assert exc.value.status_code == 400
    spool.read.assert_not_called()
    assert not (config.DATA_DIR / ("a" * 32) / "meta.json").exists()


def test_voicing_route_returns_six_playable_frets(client):
    r = client.get("/api/theory/voicing", params={"chord": "C"})
    assert r.status_code == 200, r.text
    frets = r.json()
    assert len(frets) == 6
    assert all(fret is None or (isinstance(fret, int) and 0 <= fret <= 12) for fret in frets)
    assert any(fret is not None for fret in frets)


def test_voicing_route_mutes_unknown_symbols(client):
    r = client.get("/api/theory/voicing", params={"chord": "not a chord"})
    assert r.status_code == 200, r.text
    assert r.json() == [None] * 6


def test_audio_route_streams_validated_song_audio(client):
    song_id = "4" * 32
    wav = config.DATA_DIR / song_id / "audio.wav"
    wav.parent.mkdir(parents=True, exist_ok=True)
    wav.write_bytes(b"RIFF-local-wav")

    r = client.get(f"/api/songs/{song_id}/audio")

    assert r.status_code == 200, r.text
    assert r.headers["content-type"].startswith("audio/wav")
    assert r.content == b"RIFF-local-wav"


def test_audio_route_rejects_bad_id_and_missing_file(client):
    assert client.get("/api/songs/" + "z" * 32 + "/audio").status_code == 400
    assert client.get("/api/songs/" + "5" * 32 + "/audio").status_code == 404


def test_waveform_route_returns_real_amplitude_peaks(client):
    import numpy as np
    import soundfile as sf

    song_id = "6" * 32
    wav = config.DATA_DIR / song_id / "audio.wav"
    wav.parent.mkdir(parents=True, exist_ok=True)
    t = np.linspace(0, 0.5, 11025, endpoint=False)
    sf.write(wav, np.sin(2 * np.pi * 220 * t).astype("float32"), 22050)

    r = client.get(f"/api/songs/{song_id}/waveform?points=64")

    assert r.status_code == 200, r.text
    peaks = r.json()
    assert len(peaks) == 64
    assert max(peaks) > 0.5
    assert all(0 <= peak <= 1 for peak in peaks)


def test_transpose_route_shifts_chord_root(client):
    assert client.get("/api/theory/transpose?chord=Am&semitones=2").json() == "Bm"
    assert client.get("/api/theory/transpose?chord=N&semitones=3").json() == "N"


def test_waveform_route_validates_id_and_missing_file(client):
    assert client.get("/api/songs/" + "z" * 32 + "/waveform").status_code == 400
    assert client.get("/api/songs/" + "7" * 32 + "/waveform").status_code == 404
