import re
from pathlib import PurePath
from urllib.parse import urlparse

from server.config import ALLOWED_HOSTS, MAX_UPLOAD_BYTES

SONG_ID_PATTERN = re.compile(r"^[0-9a-f]{32}$")
ALLOWED_EXTENSIONS = {".mp3", ".wav", ".m4a", ".flac", ".ogg", ".webm"}


def validate_song_id(value: str) -> str:
    if not SONG_ID_PATTERN.fullmatch(value):
        raise ValueError("song id must be 32 lowercase hex characters")
    return value


def validate_youtube_url(value: str) -> str:
    parsed = urlparse(value)
    if parsed.scheme != "https" or parsed.hostname not in ALLOWED_HOSTS:
        raise ValueError("only https URLs on allowed YouTube hosts are accepted")
    return value


def validate_upload(filename: str, size: int) -> str:
    if PurePath(filename).suffix.lower() not in ALLOWED_EXTENSIONS:
        raise ValueError("unsupported audio file extension")
    if size > MAX_UPLOAD_BYTES:
        raise ValueError("uploaded file exceeds the size limit")
    return filename
