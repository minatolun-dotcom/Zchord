import pytest

from server.config import MAX_UPLOAD_BYTES
from server.security import validate_song_id, validate_upload, validate_youtube_url


def test_validate_song_id_rejects_traversal():
    with pytest.raises(ValueError):
        validate_song_id("../../etc/passwd")


def test_validate_song_id_accepts_uuid_hex():
    assert validate_song_id("6f1e2c3a4b5d4e6f8a9b0c1d2e3f4a5b") == "6f1e2c3a4b5d4e6f8a9b0c1d2e3f4a5b"


def test_validate_youtube_url_rejects_other_hosts():
    for url in ("http://127.0.0.1/admin", "https://evil.example/watch?v=x", "file:///etc/passwd"):
        with pytest.raises(ValueError):
            validate_youtube_url(url)


def test_validate_upload_rejects_oversize_and_bad_extension():
    with pytest.raises(ValueError):
        validate_upload("song.exe", 100)
    with pytest.raises(ValueError):
        validate_upload("song.mp3", MAX_UPLOAD_BYTES + 1)
