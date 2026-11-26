"""Content-addressed cache for stored chord analyses.

A cache key is SHA-256 over the WAV bytes, the engine id, the engine version
and the tuning-config version. Both engine tokens are required: two engines at
the same version must not share a cached analysis. Display mode is deliberately
absent: it is a view-time mapping of one rich analysis, never an analysis
input, so switching modes must not invalidate a cached result. Cached analyses
are JSON files under ``data/cache/`` and are replaced atomically.
"""

from __future__ import annotations

import hashlib
import os
import tempfile
from pathlib import Path

from server import config as server_config
from server.schemas import AnalysisResult
from server.tuning import TuningConfig

CACHE_DIR: Path = server_config.ROOT / "data" / "cache"


def cache_key(
    wav_path: Path, engine_id: str, engine_version: str, config: TuningConfig
) -> str:
    """Return a stable SHA-256 key for audio + engine id/version + config version."""
    digest = hashlib.sha256()
    digest.update(Path(wav_path).read_bytes())
    digest.update(b"\x00engine-id:")
    digest.update(engine_id.encode("utf-8"))
    digest.update(b"\x00engine-version:")
    digest.update(engine_version.encode("utf-8"))
    digest.update(b"\x00config:")
    digest.update(str(config.version).encode("ascii"))
    return digest.hexdigest()


def _cache_path(key: str) -> Path:
    """Resolve a key to a file inside CACHE_DIR, rejecting path traversal."""
    if not key or Path(key).name != key or key in {".", ".."}:
        raise ValueError("cache key must be a plain filename")
    return CACHE_DIR / f"{key}.json"


def read_cached(key: str) -> AnalysisResult | None:
    """Return the cached analysis, or None for a missing/corrupt entry."""
    path = _cache_path(key)
    try:
        payload = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return None
    try:
        return AnalysisResult.model_validate_json(payload)
    except ValueError:
        # A damaged cache entry must never fail an analysis; recompute instead.
        return None


def write_cached(key: str, result: AnalysisResult) -> None:
    """Store an analysis atomically so readers never see a partial JSON file."""
    path = _cache_path(key)
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(
        prefix=f".{path.name}.", suffix=".tmp", dir=path.parent
    )
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as stream:
            stream.write(result.model_dump_json(indent=2))
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    except BaseException:
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass
        raise
