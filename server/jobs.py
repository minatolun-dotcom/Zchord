"""Background analysis lifecycle and JSON-file persistence for songs."""

import os
import statistics
import tempfile
from pathlib import Path

from server import align, config, recognizer
from server.schemas import AnalysisResult, ChordSegment, SongMeta, Status
from server.security import validate_song_id

INSTRUMENT = "guitar"
MODEL = "baseline"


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


def _bpm_from_beats(beats: list[float]) -> float | None:
    """Estimate tempo from the median gap between consecutive beats."""
    gaps = [later - earlier for earlier, later in zip(beats, beats[1:]) if later > earlier]
    if not gaps:
        return None
    return round(60 / statistics.median(gaps), 1)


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


def start_job(song_id: str, wav_path: Path, source: str) -> None:
    """Run recognition in a FastAPI background task and persist the result."""
    meta = get_song(song_id)
    meta.status = Status.PROCESSING
    meta.error = None
    meta.source = source
    _write(_meta_path(song_id), meta)
    try:
        frames = recognizer.predict_chords(Path(wav_path))
        beats = align.beat_grid(Path(wav_path))
        segments = align.snap_segments(frames, beats)
        analysis = AnalysisResult(
            segments=segments,
            instrument=INSTRUMENT,
            model=MODEL,
            bpm=_bpm_from_beats(beats),
        )
    except Exception as exc:
        fail_job(song_id, _error_text(exc))
        return
    _write(_analysis_path(song_id), analysis)
    meta.status = Status.READY
    meta.error = None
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
    corrected = AnalysisResult(
        segments=checked,
        instrument=existing.instrument,
        model=existing.model,
        bpm=existing.bpm,
    )
    _write(_analysis_path(song_id), corrected)
