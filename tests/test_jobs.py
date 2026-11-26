"""Job persistence must never expose a half-written JSON file to a poller."""

import json
import os
import threading
from pathlib import Path

import pytest

import server.config as config
import server.jobs as jobs
from server.schemas import SongMeta, Status


@pytest.fixture
def data_dir(tmp_path, monkeypatch):
    target = tmp_path / "songs"
    monkeypatch.setattr(config, "DATA_DIR", target)
    return target


def _meta(song_id: str, title: str) -> SongMeta:
    return SongMeta(id=song_id, title=title, source="upload", status=Status.QUEUED)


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
