import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

import server.ingest as ingest


@pytest.fixture(autouse=True)
def _isolated_data_dir(tmp_path, monkeypatch):
    """Keep every ingest test away from the real DATA_DIR."""
    monkeypatch.setattr(ingest, "DATA_DIR", tmp_path / "songs")


def _stdout(text: str = "") -> SimpleNamespace:
    return SimpleNamespace(stdout=text, stderr="", returncode=0)


def _is_ytdlp(argv: list[str]) -> bool:
    return (
        argv[0] == "yt-dlp"
        or (len(argv) > 2 and argv[0] == sys.executable and argv[1:3] == ["-m", "yt_dlp"])
    )


def _recording_run(*, duration: str = "120"):
    calls = []

    def fake_run(argv, **kwargs):
        calls.append((list(argv), kwargs))
        if argv[0] == "ffprobe":
            return _stdout(duration)
        if argv[0] == "ffmpeg":
            out = Path(argv[-1])
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_bytes(b"WAV")
        return _stdout()

    return fake_run, calls


def test_download_youtube_failure_is_explicit(tmp_path, monkeypatch):
    def fake_run(*a, **kw): raise subprocess.CalledProcessError(1, "yt-dlp")
    monkeypatch.setattr(ingest.subprocess, "run", fake_run)
    with pytest.raises(ingest.IngestError, match="YouTube audio could not be downloaded"):
        ingest.download_youtube("a" * 32, "https://www.youtube.com/watch?v=dQw4w9WgXcQ")


def test_search_youtube_parses_flat_results(monkeypatch):
    monkeypatch.setattr(ingest.subprocess, "run", lambda *a, **kw: SimpleNamespace(stdout=json.dumps({"id": "abc", "title": "Song", "channel": "Band", "duration": 228, "thumbnail": "http://t", "webpage_url": "https://www.youtube.com/watch?v=abc"}) + "\n"))
    results = ingest.search_youtube("song name")
    assert results[0].url == "https://www.youtube.com/watch?v=abc"


def test_search_youtube_uses_thumbnail_list_from_flat_results(monkeypatch):
    item = {
        "id": "abc",
        "title": "Song",
        "channel": "Band",
        "duration": 228,
        "thumbnails": [
            {"url": "http://small", "height": 90},
            {"url": "http://large", "height": 480},
        ],
    }
    monkeypatch.setattr(
        ingest.subprocess,
        "run",
        lambda *a, **kw: SimpleNamespace(stdout=json.dumps(item) + "\n"),
    )
    assert ingest.search_youtube("song")[0].thumbnail == "http://large"


def test_search_youtube_derives_thumbnail_from_video_id(monkeypatch):
    monkeypatch.setattr(
        ingest.subprocess,
        "run",
        lambda *a, **kw: SimpleNamespace(
            stdout=json.dumps({"id": "abc", "title": "Song", "duration": 228}) + "\n"
        ),
    )
    assert ingest.search_youtube("song")[0].thumbnail == (
        "https://i.ytimg.com/vi/abc/hqdefault.jpg"
    )


def test_search_youtube_uses_active_interpreter_module(monkeypatch):
    calls = []

    def fake_run(argv, **kwargs):
        calls.append(list(argv))
        return SimpleNamespace(stdout="")

    monkeypatch.setattr(ingest.subprocess, "run", fake_run)
    assert ingest.search_youtube("song name") == []
    assert calls[0][:3] == [sys.executable, "-m", "yt_dlp"]


def test_download_youtube_uses_active_interpreter_module(monkeypatch):
    song_id = "c" * 32
    calls = []

    def fake_run(argv, **kwargs):
        calls.append(list(argv))
        if argv[0] == "ffprobe":
            return _stdout("120")
        if argv[0] == "ffmpeg":
            Path(argv[-1]).write_bytes(b"WAV")
            return _stdout()
        if _is_ytdlp(argv):
            (ingest.DATA_DIR / song_id / "source.webm").write_bytes(b"video")
        return _stdout()

    monkeypatch.setattr(ingest.subprocess, "run", fake_run)
    ingest.download_youtube(song_id, "https://www.youtube.com/watch?v=abc")
    assert calls[0][:3] == [sys.executable, "-m", "yt_dlp"]


def test_ingest_error_exposes_message():
    error = ingest.IngestError("boom")
    assert str(error) == "boom"
    assert error.message == "boom"


def test_save_upload_writes_source_and_returns_audio_wav(monkeypatch):
    fake_run, calls = _recording_run()
    monkeypatch.setattr(ingest.subprocess, "run", fake_run)

    song_id = "b" * 32
    audio = ingest.save_upload(song_id, "song.MP3", b"ID3data")

    assert audio == ingest.DATA_DIR / song_id / "audio.wav"
    assert (ingest.DATA_DIR / song_id / "upload.mp3").read_bytes() == b"ID3data"
    ffmpeg_argv = next(argv for argv, _ in calls if argv[0] == "ffmpeg")
    assert ffmpeg_argv[ffmpeg_argv.index("-ac") + 1] == "1"
    assert ffmpeg_argv[ffmpeg_argv.index("-ar") + 1] == "22050"
    assert ffmpeg_argv[-1] == str(audio)
    assert all(isinstance(argv, list) and "timeout" in kw for argv, kw in calls)


def test_save_upload_derives_path_from_song_id_not_filename(monkeypatch):
    fake_run, _ = _recording_run()
    monkeypatch.setattr(ingest.subprocess, "run", fake_run)

    song_id = "c" * 32
    audio = ingest.save_upload(song_id, "../../evil/song.mp3", b"bytes")

    assert audio == ingest.DATA_DIR / song_id / "audio.wav"
    assert not (ingest.DATA_DIR / "evil").exists()
    assert sorted(p.name for p in (ingest.DATA_DIR / song_id).iterdir()) == [
        "audio.wav",
        "upload.mp3",
    ]


def test_save_upload_rejects_bad_extension_and_song_id(monkeypatch):
    monkeypatch.setattr(
        ingest.subprocess,
        "run",
        lambda *a, **k: pytest.fail("subprocess must not run on invalid input"),
    )
    with pytest.raises(ingest.IngestError):
        ingest.save_upload("d" * 32, "song.exe", b"x")
    with pytest.raises(ingest.IngestError):
        ingest.save_upload("../evil", "song.mp3", b"x")


def test_download_youtube_success(monkeypatch):
    song_id = "e" * 32
    calls = []

    def fake_run(argv, **kwargs):
        calls.append((list(argv), kwargs))
        if _is_ytdlp(argv):
            src = ingest.DATA_DIR / song_id / "source.webm"
            src.parent.mkdir(parents=True, exist_ok=True)
            src.write_bytes(b"WEBM")
            return _stdout()
        if argv[0] == "ffprobe":
            return _stdout("180")
        if argv[0] == "ffmpeg":
            Path(argv[-1]).write_bytes(b"WAV")
            return _stdout()
        raise AssertionError(argv)

    monkeypatch.setattr(ingest.subprocess, "run", fake_run)

    audio = ingest.download_youtube(song_id, "https://youtu.be/abc")

    assert audio == ingest.DATA_DIR / song_id / "audio.wav"
    ytdlp = next(argv for argv, _ in calls if _is_ytdlp(argv))
    assert "-f" in ytdlp and "bestaudio" in ytdlp
    assert "-o" in ytdlp
    assert ytdlp[-1] == "https://youtu.be/abc"
    assert all("timeout" in kw for _, kw in calls)


def test_download_youtube_removes_stale_source_before_download(monkeypatch):
    song_id = "1" * 32
    directory = ingest.DATA_DIR / song_id
    directory.mkdir(parents=True)
    stale = directory / "source.m4a"
    stale.write_bytes(b"STALE")

    def fake_run(argv, **kwargs):
        if _is_ytdlp(argv):
            assert not stale.exists(), "stale source must be deleted before yt-dlp runs"
            (directory / "source.webm").write_bytes(b"NEW")
            return _stdout()
        if argv[0] == "ffprobe":
            return _stdout("60")
        if argv[0] == "ffmpeg":
            assert argv[argv.index("-i") + 1] == str(directory / "source.webm")
            Path(argv[-1]).write_bytes(b"WAV")
            return _stdout()
        raise AssertionError(argv)

    monkeypatch.setattr(ingest.subprocess, "run", fake_run)

    audio = ingest.download_youtube(song_id, "https://youtube.com/watch?v=new")

    assert audio == directory / "audio.wav"
    assert not stale.exists()
    assert sorted(p.name for p in directory.iterdir()) == ["audio.wav", "source.webm"]


def test_download_youtube_rejects_invalid_url(monkeypatch):
    monkeypatch.setattr(
        ingest.subprocess,
        "run",
        lambda *a, **k: pytest.fail("subprocess must not run on invalid input"),
    )
    with pytest.raises(ingest.IngestError):
        ingest.download_youtube("f" * 32, "https://evil.example/watch?v=x")


def test_download_timeout_becomes_ingest_error(monkeypatch):
    def fake_run(*a, **kw): raise subprocess.TimeoutExpired("yt-dlp", 300)
    monkeypatch.setattr(ingest.subprocess, "run", fake_run)
    with pytest.raises(ingest.IngestError, match="YouTube audio could not be downloaded"):
        ingest.download_youtube("a" * 32, "https://youtube.com/watch?v=x")


def test_to_wav_rejects_audio_over_duration_limit(monkeypatch):
    fake_run, calls = _recording_run(duration=str(ingest.MAX_DURATION_SECONDS + 1))
    monkeypatch.setattr(ingest.subprocess, "run", fake_run)

    with pytest.raises(ingest.IngestError, match="limit"):
        ingest.to_wav(ingest.DATA_DIR / ("0" * 32) / "upload.wav")

    assert not any(argv[0] == "ffmpeg" for argv, _ in calls)


def test_to_wav_rejects_source_outside_data_tree(monkeypatch, tmp_path):
    fake_run, calls = _recording_run()
    monkeypatch.setattr(ingest.subprocess, "run", fake_run)

    outside = tmp_path / "not-a-song" / "upload.wav"
    outside.parent.mkdir(parents=True)
    outside.write_bytes(b"WAV")

    with pytest.raises(ingest.IngestError):
        ingest.to_wav(outside)

    assert calls == []


def test_to_wav_rejects_source_in_non_hex_song_dir(monkeypatch):
    fake_run, calls = _recording_run()
    monkeypatch.setattr(ingest.subprocess, "run", fake_run)

    bad = ingest.DATA_DIR / "not-a-song-id" / "upload.wav"

    with pytest.raises(ingest.IngestError):
        ingest.to_wav(bad)

    assert calls == []


def test_search_youtube_parses_multiple_results(monkeypatch):
    payload = [
        {
            "id": "a1",
            "title": "One",
            "channel": "Band",
            "duration": 100,
            "thumbnail": "http://t1",
            "webpage_url": "https://youtube.com/watch?v=a1",
        },
        {
            "id": "a2",
            "title": "Two",
            "channel": "Band2",
            "duration": 200.5,
            "thumbnail": "http://t2",
            "webpage_url": "https://youtube.com/watch?v=a2",
        },
    ]
    monkeypatch.setattr(
        ingest.subprocess,
        "run",
        lambda *a, **kw: _stdout("\n".join(json.dumps(p) for p in payload) + "\n"),
    )

    results = ingest.search_youtube("test query")

    assert [r.id for r in results] == ["a1", "a2"]
    assert results[1].duration == 200.5
    assert results[1].url == "https://youtube.com/watch?v=a2"


def test_search_youtube_uses_flat_playlist_and_timeout(monkeypatch):
    calls = []

    def fake_run(argv, **kwargs):
        calls.append((list(argv), kwargs))
        return _stdout()

    monkeypatch.setattr(ingest.subprocess, "run", fake_run)

    ingest.search_youtube("hello world")

    argv, kwargs = calls[0]
    assert "ytsearch8:hello world" in argv
    assert "--dump-json" in argv and "--flat-playlist" in argv
    assert kwargs["timeout"] == 60
    assert kwargs.get("shell") in (None, False)


def test_search_youtube_failure_is_explicit(monkeypatch):
    def fake_run(*a, **kw): raise subprocess.CalledProcessError(1, "yt-dlp")
    monkeypatch.setattr(ingest.subprocess, "run", fake_run)
    with pytest.raises(ingest.IngestError, match="YouTube search"):
        ingest.search_youtube("x")
