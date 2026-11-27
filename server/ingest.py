"""Local-first audio ingest: uploads, YouTube downloads and YouTube search."""

import json
import subprocess
import sys
from pathlib import Path, PurePath
from urllib.parse import quote

from server.config import DATA_DIR, MAX_DURATION_SECONDS
from server.schemas import SearchResult
from server.security import validate_song_id, validate_upload, validate_youtube_url

DOWNLOAD_TIMEOUT = 300
SEARCH_TIMEOUT = 60

_YOUTUBE_DOWNLOAD_ERROR = (
    "YouTube audio could not be downloaded; "
    "open it in YouTube or paste a local file"
)
_DURATION_ERROR = "Audio duration could not be determined"


class IngestError(Exception):
    """Raised for any failure while acquiring or converting audio."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


def _validated_song_id(song_id: str) -> str:
    try:
        return validate_song_id(song_id)
    except ValueError as exc:
        raise IngestError(str(exc)) from exc


def _song_dir(song_id: str) -> Path:
    directory = DATA_DIR / _validated_song_id(song_id)
    directory.mkdir(parents=True, exist_ok=True)
    return directory


def _validated_source_dir(src: Path) -> Path:
    """Accept only sources directly inside a validated song directory."""
    directory = src.parent
    if directory.parent != DATA_DIR:
        raise IngestError("source must be inside DATA_DIR/<32-hex song id>")
    _validated_song_id(directory.name)
    return directory


def _yt_dlp_argv(*args: str) -> list[str]:
    # Run the installed module with the active interpreter: yt-dlp lives in the
    # project venv and is not guaranteed to be on the server process's PATH.
    return [sys.executable, "-m", "yt_dlp", *args]


def _run(argv: list[str], *, timeout: int) -> "subprocess.CompletedProcess[str]":
    # argv list (never shell=True) with an explicit timeout so a stalled
    # yt-dlp/ffmpeg cannot hang the API indefinitely.
    return subprocess.run(
        argv,
        capture_output=True,
        text=True,
        check=True,
        timeout=timeout,
    )


def _run_or_raise(argv: list[str], *, timeout: int, message: str):
    try:
        return _run(argv, timeout=timeout)
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired, OSError) as exc:
        raise IngestError(message) from exc


def _as_float(value: object) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def save_upload(song_id: str, filename: str, data: bytes) -> Path:
    """Store an uploaded file under the validated song id and convert it."""
    try:
        safe_name = validate_upload(filename, len(data))
    except ValueError as exc:
        raise IngestError(str(exc)) from exc

    # validate_upload only guarantees a safe, allow-listed suffix. Build the
    # stored name from that suffix alone; never use the raw filename as a path.
    extension = PurePath(safe_name).suffix.lower()
    directory = _song_dir(song_id)
    source = directory / f"upload{extension}"
    source.write_bytes(data)
    return to_wav(source)


def download_youtube(song_id: str, url: str) -> Path:
    """Download the best audio stream for a YouTube URL and convert it."""
    try:
        target_url = validate_youtube_url(url)
    except ValueError as exc:
        raise IngestError(str(exc)) from exc

    directory = _song_dir(song_id)
    # A prior run may have left a source.* behind; remove it before downloading
    # so the post-download glob cannot pick the wrong, stale file.
    for old_source in directory.glob("source.*"):
        if old_source.is_file():
            old_source.unlink()
    output_template = str(directory / "source.%(ext)s")
    _run_or_raise(
        _yt_dlp_argv("-f", "bestaudio", "-o", output_template, target_url),
        timeout=DOWNLOAD_TIMEOUT,
        message=_YOUTUBE_DOWNLOAD_ERROR,
    )
    sources = sorted(directory.glob("source.*"))
    if not sources:
        raise IngestError(_YOUTUBE_DOWNLOAD_ERROR)
    return to_wav(sources[0])


def to_wav(src: Path) -> Path:
    """Convert ``src`` to mono 22,050 Hz WAV at ``<dir>/audio.wav``."""
    directory = _validated_source_dir(src)
    destination = directory / "audio.wav"
    probe = _run_or_raise(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(src),
        ],
        timeout=DOWNLOAD_TIMEOUT,
        message=_DURATION_ERROR,
    )
    try:
        duration = float(probe.stdout.strip())
    except (AttributeError, ValueError) as exc:
        raise IngestError(_DURATION_ERROR) from exc
    if duration > MAX_DURATION_SECONDS:
        raise IngestError(f"Audio exceeds the {MAX_DURATION_SECONDS}-second limit")

    _run_or_raise(
        [
            "ffmpeg",
            "-y",
            "-i",
            str(src),
            "-ac",
            "1",
            "-ar",
            "22050",
            str(destination),
        ],
        timeout=DOWNLOAD_TIMEOUT,
        message="Audio could not be converted to WAV",
    )
    return destination


def _thumbnail_url(item: dict, video_id: str) -> str:
    """Flat playlist JSON has `thumbnails`, not the `thumbnail` of a full video."""
    explicit = str(item.get("thumbnail") or "").strip()
    if explicit:
        return explicit
    thumbnails = item.get("thumbnails")
    if isinstance(thumbnails, list):
        urls = [
            str(entry.get("url") or "").strip()
            for entry in thumbnails
            if isinstance(entry, dict) and entry.get("url")
        ]
        if urls:
            return urls[-1]
    return f"https://i.ytimg.com/vi/{quote(video_id, safe='')}/hqdefault.jpg"


def search_youtube(query: str) -> list[SearchResult]:
    """Search YouTube and return up to eight flat-playlist results."""
    result = _run_or_raise(
        _yt_dlp_argv(
            f"ytsearch8:{query}",
            "--dump-json",
            "--flat-playlist",
            "--socket-timeout",
            "10",
        ),
        timeout=SEARCH_TIMEOUT,
        message="YouTube search could not be completed",
    )

    results: list[SearchResult] = []
    for line in result.stdout.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            item = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(item, dict):
            continue
        video_id = str(item.get("id") or "").strip()
        if not video_id:
            continue
        results.append(
            SearchResult(
                id=video_id,
                title=str(item.get("title") or ""),
                channel=str(item.get("channel") or item.get("uploader") or ""),
                duration=_as_float(item.get("duration")),
                thumbnail=_thumbnail_url(item, video_id),
                url=str(
                    item.get("webpage_url")
                    or f"https://www.youtube.com/watch?v={video_id}"
                ),
            )
        )
    return results
