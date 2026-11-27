"""Background analysis lifecycle and JSON-file persistence for songs."""

import os
import tempfile
from pathlib import Path

# ``align`` and ``recognizer`` stay imported here so the existing monkeypatch-
# based tests can still stub them; the legacy engine calls the same modules.
from server import align, cache, config, engine, ingest, recognizer
from server.schemas import AnalysisResult, ChordSegment, SongMeta, Status
from server.security import validate_song_id
from server.tuning import TuningConfig

# Kept as aliases for callers that import these from jobs; single source of
# truth now lives with the engine that builds the result.
INSTRUMENT = engine.INSTRUMENT
MODEL = engine.MODEL


class SongNotFound(LookupError):
    """Raised when a validated song id has no stored metadata."""


def _song_dir(song_id: str) -> Path:
    return config.DATA_DIR / validate_song_id(song_id)


def _meta_path(song_id: str) -> Path:
    return _song_dir(song_id) / "meta.json"


def _analysis_path(song_id: str) -> Path:
    return _song_dir(song_id) / "analysis.json"


def _write(path: Path, model: SongMeta | AnalysisResult) -> None:
    """Replace a JSON file atomically so a 1 s poll never reads a partial write."""
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = model.model_dump_json(indent=2)
    handle, temporary = tempfile.mkstemp(
        prefix=f".{path.name}.", suffix=".tmp", dir=path.parent
    )
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    except BaseException:
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass
        raise


def _error_text(exc: Exception) -> str:
    return str(exc) or exc.__class__.__name__


def create_job(song_id: str, title: str, source: str) -> SongMeta:
    """Persist a queued job before ingest starts so polling can see it."""
    meta = SongMeta(
        id=validate_song_id(song_id),
        title=title,
        source=source,
        status=Status.QUEUED,
    )
    _write(_meta_path(song_id), meta)
    return meta


def get_song(song_id: str) -> SongMeta:
    """Return the persisted metadata for a validated song id."""
    path = _meta_path(song_id)
    if not path.is_file():
        raise SongNotFound(song_id)
    return SongMeta.model_validate_json(path.read_text(encoding="utf-8"))


def get_analysis(song_id: str) -> AnalysisResult | None:
    """Return the saved timeline, or None while one does not exist yet."""
    path = _analysis_path(song_id)
    if not path.is_file():
        return None
    return AnalysisResult.model_validate_json(path.read_text(encoding="utf-8"))


def fail_job(song_id: str, error: str) -> SongMeta:
    """Mark a job failed with a readable error and no fabricated timeline."""
    path = _analysis_path(song_id)
    if path.is_file():
        path.unlink()
    meta = get_song(song_id)
    meta.status = Status.FAILED
    meta.error = error or "Analysis failed"
    _write(_meta_path(song_id), meta)
    return meta


def set_progress(song_id: str, progress: float, stage: str) -> None:
    """Publish a coarse analysis stage so a polling UI can show real activity."""
    meta = get_song(song_id)
    if meta.status not in (Status.QUEUED, Status.PROCESSING):
        return
    meta.progress = min(1.0, max(0.0, progress))
    meta.progress_stage = stage
    _write(_meta_path(song_id), meta)


def start_youtube_job(song_id: str, url: str) -> None:
    """Fetch audio in the background; the POST returns a queued job immediately."""
    set_progress(song_id, 0.05, "Getting audio")
    try:
        wav_path = ingest.download_youtube(song_id, url)
    except Exception as exc:
        fail_job(song_id, _error_text(exc))
        return
    start_job(song_id, wav_path, "youtube")


def start_job(song_id: str, wav_path: Path, source: str) -> None:
    """Run recognition in a FastAPI background task and persist the result."""
    meta = get_song(song_id)
    meta.status = Status.PROCESSING
    meta.error = None
    meta.source = source
    _write(_meta_path(song_id), meta)
    set_progress(song_id, 0.1, "Reading audio")
    try:
        wav = Path(wav_path)
        instance = engine.get_engine()
        set_progress(song_id, 0.45, "Finding chords")
        # The cache holds raw engine output only. Corrections live solely in
        # the per-song analysis.json and are never written back to the cache.
        key = cache.cache_key(
            wav,
            instance.name,
            getattr(instance, "engine_version", "1"),
            TuningConfig(),
        )
        analysis = cache.read_cached(key)
        if analysis is None:
            analysis = instance.analyze(wav)
            cache.write_cached(key, analysis)
    except Exception as exc:
        fail_job(song_id, _error_text(exc))
        return
    set_progress(song_id, 0.8, "Preparing timeline")
    _write(_analysis_path(song_id), analysis)
    meta.status = Status.READY
    meta.error = None
    meta.progress = 1.0
    meta.progress_stage = "Ready"
    _write(_meta_path(song_id), meta)


def save_correction(song_id: str, segments: list[ChordSegment]) -> None:
    """Validate the supplied segments and rewrite the existing timeline."""
    checked: list[ChordSegment] = []
    for segment in segments:
        item = ChordSegment.model_validate(segment)
        if item.start < 0 or item.end <= item.start:
            raise ValueError("each segment must have 0 <= start < end")
        checked.append(item)
    existing = get_analysis(song_id)
    if existing is None:
        raise SongNotFound(song_id)
    # A correction is not a re-analysis: copy every recorded field (engine
    # identity, key regions, match strengths, ...) and replace only segments.
    corrected = existing.model_copy(update={"segments": checked})
    _write(_analysis_path(song_id), corrected)
