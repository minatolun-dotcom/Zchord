"""Job persistence must never expose a half-written JSON file to a poller."""

import json
import os
import threading
from pathlib import Path

import numpy as np
import pytest

import server.cache as cache
import server.config as config
import server.jobs as jobs
from server.recognizer import FramePrediction
from server.schemas import SongMeta, Status


@pytest.fixture
def data_dir(tmp_path, monkeypatch):
    target = tmp_path / "songs"
    monkeypatch.setattr(config, "DATA_DIR", target)
    return target


def _meta(song_id: str, title: str) -> SongMeta:
    return SongMeta(id=song_id, title=title, source="upload", status=Status.QUEUED)


def test_start_job_reports_progress_and_stage(data_dir, tmp_path, monkeypatch):
    song_id = "c" * 32
    wav = tmp_path / "audio.wav"
    wav.write_bytes(b"WAV")
    jobs.create_job(song_id, "Song", "upload")
    monkeypatch.setattr(cache, "CACHE_DIR", tmp_path / "cache")
    observed: list[tuple[float | None, str | None]] = []

    class StubEngine:
        name = "stub"

        def analyze(self, path):
            meta = jobs.get_song(song_id)
            observed.append((meta.progress, meta.progress_stage))
            return jobs.AnalysisResult(segments=[], instrument="guitar", model="stub")

    monkeypatch.setattr(jobs.engine, "get_engine", lambda: StubEngine())

    jobs.start_job(song_id, wav, "upload")

    assert observed == [(0.45, "Finding chords")]
    final = jobs.get_song(song_id)
    assert final.progress == 1.0
    assert final.progress_stage == "Ready"


def test_start_youtube_job_downloads_in_background(data_dir, tmp_path, monkeypatch):
    song_id = "d" * 32
    wav = tmp_path / "audio.wav"
    wav.write_bytes(b"WAV")
    jobs.create_job(song_id, "Song", "youtube")
    monkeypatch.setattr(cache, "CACHE_DIR", tmp_path / "cache")
    monkeypatch.setattr(jobs.ingest, "download_youtube", lambda sid, url: wav)
    analysed: list[Path] = []

    class StubEngine:
        name = "stub"

        def analyze(self, path):
            analysed.append(path)
            return jobs.AnalysisResult(segments=[], instrument="guitar", model="stub")

    monkeypatch.setattr(jobs.engine, "get_engine", lambda: StubEngine())

    jobs.start_youtube_job(song_id, "https://youtu.be/abc")

    assert analysed == [wav]
    assert jobs.get_song(song_id).status == Status.READY


def test_start_job_stores_bpm_from_beat_grid(data_dir, tmp_path, monkeypatch):
    song_id = "b" * 32
    wav = tmp_path / "audio.wav"
    wav.write_bytes(b"WAV")
    jobs.create_job(song_id, "Song", "upload")
    monkeypatch.setattr(jobs.recognizer, "load_audio", lambda path: np.zeros(22050, dtype="float32"))
    monkeypatch.setattr(
        jobs.recognizer,
        "compute_chroma",
        lambda audio: (np.tile(np.eye(12)[0], (2, 1)).T, np.arange(2) * 0.1),
    )
    monkeypatch.setattr(
        jobs.recognizer,
        "predict_chords",
        lambda path, *_args: [FramePrediction(time=0.0, symbol="C", confidence=0.9)],
    )
    monkeypatch.setattr(jobs.align, "beat_grid", lambda path: [0.0, 0.5, 1.0, 1.5])

    jobs.start_job(song_id, wav, "upload")

    assert jobs.get_analysis(song_id).bpm == 120.0


def test_start_job_reuses_cached_analysis_for_identical_audio(
    data_dir, tmp_path, monkeypatch
):
    import server.cache as cache
    from server.schemas import AnalysisResult, ChordSegment
    from server.tuning import TuningConfig

    monkeypatch.setattr(cache, "CACHE_DIR", tmp_path / "cache")
    calls: list[Path] = []

    class CountingEngine:
        name = "legacy"

        def analyze(self, wav: Path) -> AnalysisResult:
            calls.append(Path(wav))
            return AnalysisResult(
                segments=[ChordSegment(start=0.0, end=1.0, chord="C", confidence=0.9)],
                instrument="guitar",
                model="baseline",
                engine=self.name,
            )

    monkeypatch.setattr(jobs.engine, "get_engine", CountingEngine)
    wav = tmp_path / "audio.wav"
    wav.write_bytes(b"WAV")

    analyses = []
    for song_id in ("c" * 32, "d" * 32):
        jobs.create_job(song_id, "Song", "upload")
        jobs.start_job(song_id, wav, "upload")
        assert jobs.get_song(song_id).status == Status.READY
        analyses.append(jobs.get_analysis(song_id))

    assert len(calls) == 1  # a second job with identical audio reuses the cache
    assert analyses[0] == analyses[1]
    key = cache.cache_key(wav, "legacy", "1", TuningConfig())
    assert (tmp_path / "cache" / f"{key}.json").is_file()


def test_atomic_write_leaves_no_temp_files_and_readers_see_complete_json(
    data_dir, monkeypatch
):
    song_id = "a" * 32
    target = data_dir / song_id / "meta.json"
    observed = []
    real_replace = os.replace

    def observing_replace(source, destination):
        # A reader opening the source before the swap sees the whole document.
        observed.append(json.loads(Path(source).read_text(encoding="utf-8")))
        return real_replace(source, destination)

    monkeypatch.setattr(jobs.os, "replace", observing_replace)

    for title in ("First", "Second"):
        jobs._write(target, _meta(song_id, title))

    assert [item["title"] for item in observed] == ["First", "Second"]
    assert sorted(path.name for path in target.parent.iterdir()) == ["meta.json"]
    assert json.loads(target.read_text(encoding="utf-8"))["title"] == "Second"


def test_concurrent_reader_never_sees_partial_json(data_dir):
    song_id = "b" * 32
    target = data_dir / song_id / "meta.json"
    jobs._write(target, _meta(song_id, "initial"))
    errors = []
    ready = threading.Event()
    stop = threading.Event()

    def reader():
        ready.set()
        while not stop.is_set():
            try:
                json.loads(target.read_text(encoding="utf-8"))
            except json.JSONDecodeError as exc:
                errors.append(exc)

    thread = threading.Thread(target=reader)
    thread.start()
    ready.wait(timeout=5)
    try:
        for index in range(100):
            jobs._write(target, _meta(song_id, f"Title {index}"))
    finally:
        stop.set()
        thread.join(timeout=5)

    assert errors == []
    assert not list(target.parent.glob("*.tmp"))
    assert not list(target.parent.glob(".*.tmp"))
    assert json.loads(target.read_text(encoding="utf-8"))["title"] == "Title 99"
