import logging
import os
import re
import secrets
from contextlib import asynccontextmanager
from pathlib import Path

import numpy as np
import soundfile as sf

from fastapi import (
    BackgroundTasks,
    FastAPI,
    File,
    Form,
    HTTPException,
    Query,
    UploadFile,
)
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict

from server import config, ingest, jobs, theory
from server.schemas import (
    AnalysisResult,
    ChordSegment,
    SearchResult,
    SongMeta,
    Status,
)
from server.security import validate_song_id, validate_upload, validate_youtube_url

logger = logging.getLogger(__name__)


class YouTubeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    url: str
    song_id: str | None = None
    title: str | None = None


class SegmentsUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    segments: list[ChordSegment]


class SongResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    meta: SongMeta
    analysis: AnalysisResult | None
    status: Status


@asynccontextmanager
async def lifespan(app: FastAPI):
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    config.BENCHMARK_DIR.mkdir(parents=True, exist_ok=True)
    yield


app = FastAPI(lifespan=lifespan)
# Local-only browser origins stay exactly as they were; the admin routes below
# add no auth in v1 and never change server-wide CORS.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# The benchmark writes its human-readable report; admin reads that artifact,
# never runs or mutates a benchmark as a side effect of a GET request.
ADMIN_REPORT_PATH: Path = config.ROOT / "docs" / "accuracy-v2.md"
_ADMIN_TRACK_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.#-]{0,127}$")


def _song_id(value: str | None) -> str:
    if value is None:
        return secrets.token_hex(16)
    try:
        return validate_song_id(value)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


def _validated_url(value: str) -> str:
    try:
        return validate_youtube_url(value)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


def _fail_ingest(song_id: str, exc: Exception) -> SongMeta:
    message = exc.message if isinstance(exc, ingest.IngestError) else str(exc)
    return jobs.fail_job(song_id, message or exc.__class__.__name__)


@app.get("/api/health")
@app.get("/health")
def health():
    return {"ok": True}


@app.post("/api/songs/upload", response_model=SongMeta)
def upload_song(
    background_tasks: BackgroundTasks,
    file: UploadFile | None = File(default=None),
    song_id: str | None = Form(default=None),
    title: str | None = Form(default=None),
) -> SongMeta:
    song_id = _song_id(song_id)
    if file is None:
        raise HTTPException(status_code=400, detail="audio file is required")
    # The spooled upload knows its size; reject oversize bodies before buffering
    # them. FastAPI runs this sync handler in its threadpool, off the event loop.
    spooled = file.file
    spooled.seek(0, os.SEEK_END)
    size = spooled.tell()
    spooled.seek(0)
    try:
        filename = validate_upload(file.filename or "", size)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    data = spooled.read()
    meta = jobs.create_job(song_id, title or filename, "upload")
    try:
        wav_path = ingest.save_upload(song_id, filename, data)
    except Exception as exc:
        return _fail_ingest(song_id, exc)
    background_tasks.add_task(jobs.start_job, song_id, wav_path, "upload")
    return meta


@app.post("/api/songs/youtube", response_model=SongMeta)
def analyze_youtube(
    payload: YouTubeRequest, background_tasks: BackgroundTasks
) -> SongMeta:
    song_id = _song_id(payload.song_id)
    target_url = _validated_url(payload.url)
    meta = jobs.create_job(song_id, payload.title or "YouTube audio", "youtube")
    try:
        wav_path = ingest.download_youtube(song_id, target_url)
    except Exception as exc:
        return _fail_ingest(song_id, exc)
    background_tasks.add_task(jobs.start_job, song_id, wav_path, "youtube")
    return meta


@app.get("/api/youtube/search", response_model=list[SearchResult])
def youtube_search(q: str = Query(..., min_length=1, max_length=200)) -> list[SearchResult]:
    try:
        return ingest.search_youtube(q)
    except ingest.IngestError as exc:
        raise HTTPException(status_code=400, detail=exc.message) from exc


@app.get("/api/theory/voicing", response_model=tuple[int | None, ...])
def chord_voicing(
    chord: str = Query(..., min_length=1, max_length=64),
) -> tuple[int | None, ...]:
    """Return one fret per guitar string (null means muted) for a chord symbol."""
    return theory.voicing(chord)


@app.get("/api/songs/{song_id}/audio")
def song_audio(song_id: str) -> FileResponse:
    song_id = _song_id(song_id)
    wav_path = config.DATA_DIR / song_id / "audio.wav"
    if not wav_path.is_file():
        raise HTTPException(status_code=404, detail="Audio not found")
    return FileResponse(wav_path, media_type="audio/wav")


@app.get("/api/theory/transpose", response_model=str)
def transpose_chord(
    chord: str = Query(..., min_length=1, max_length=64),
    semitones: int = Query(0, ge=-24, le=24),
) -> str:
    """Transpose a chord symbol for the capo/transpose controls."""
    return theory.transpose(chord, semitones)


@app.get("/api/songs/{song_id}/waveform", response_model=list[float])
def song_waveform(
    song_id: str,
    points: int = Query(480, ge=32, le=1200),
) -> list[float]:
    """Return amplitude peaks for a compact, real waveform drawing."""
    song_id = _song_id(song_id)
    wav_path = config.DATA_DIR / song_id / "audio.wav"
    if not wav_path.is_file():
        raise HTTPException(status_code=404, detail="Audio not found")
    data, _ = sf.read(wav_path, dtype="float32", always_2d=False)
    if data.ndim > 1:
        data = data.mean(axis=1)
    if data.size == 0:
        return [0.0] * points
    edges = np.linspace(0, data.size, points + 1, dtype=int)
    return [
        float(np.max(np.abs(data[edges[i] : edges[i + 1]])))
        if edges[i + 1] > edges[i]
        else 0.0
        for i in range(points)
    ]


@app.get("/api/songs/{song_id}", response_model=SongResponse)
def get_song(song_id: str) -> SongResponse:
    song_id = _song_id(song_id)
    try:
        meta = jobs.get_song(song_id)
    except jobs.SongNotFound as exc:
        raise HTTPException(status_code=404, detail="Song not found") from exc
    return SongResponse(
        meta=meta,
        analysis=jobs.get_analysis(song_id),
        status=meta.status,
    )


@app.patch("/api/songs/{song_id}/segments", response_model=AnalysisResult)
def patch_segments(
    song_id: str, payload: list[ChordSegment] | SegmentsUpdate
) -> AnalysisResult:
    song_id = _song_id(song_id)
    segments = payload if isinstance(payload, list) else payload.segments
    try:
        jobs.save_correction(song_id, segments)
    except jobs.SongNotFound as exc:
        raise HTTPException(status_code=404, detail="Song not found") from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    analysis = jobs.get_analysis(song_id)
    if analysis is None:
        raise HTTPException(status_code=404, detail="Song not found")
    return analysis


# --- read-only admin views -------------------------------------------------
# v1 is localhost-only by deployment/CORS and has no auth. These handlers only
# read stored artifacts (the rendered benchmark report, dataset registry and
# content-addressed cache); they never download, train, analyse or write data.


def _admin_dataset_entry(spec) -> dict:
    """Report a dataset's license facts without bypassing its use gate."""
    if spec.license == "unresolved":
        status = "blocked"
        reason = "license unresolved; not permitted for commercial or shipped use"
    elif not spec.commercial_ok:
        status = "blocked"
        reason = (
            f"{spec.license} is non-commercial and share-alike; "
            "not permitted for commercial or shipped use"
        )
    elif not spec.audio_available:
        status = "annotation_only"
        reason = (
            "annotations only; matching legally held audio must be "
            "supplied by the user"
        )
    else:
        status, reason = "ok", None
    return {
        "name": spec.name,
        "license": spec.license,
        "commercial_ok": spec.commercial_ok,
        "audio_available": spec.audio_available,
        "status": status,
        "reason": reason,
        "citation": spec.citation,
        "source_url": spec.source_url,
    }


def _admin_number(cell: str) -> tuple[float | None, str | None]:
    """Read one rendered metric cell: a number, or a blocked marker+reason."""
    text = cell.strip()
    if text.upper().startswith("BLOCKED"):
        reason = text[len("BLOCKED") :].strip()
        if reason.startswith("(") and reason.endswith(")"):
            reason = reason[1:-1].strip()
        return None, reason or None
    if text in {"", "-", "—", "null", "None"}:
        return None, None
    try:
        return float(text), None
    except ValueError:
        return None, None


_ADMIN_MODE_LINE = re.compile(r"^##\s+Mode:\s*([A-Za-z]+)\s*$")
_ADMIN_ENGINE_LINE = re.compile(
    r"^###\s+([A-Za-z0-9_]+)\s+[—–-]\s+(ok|blocked)\s+\((\d+)\s+tracks\)\s*$",
    re.IGNORECASE,
)


def _admin_report_sections() -> dict:
    """Parse the latest rendered benchmark report into honest, typed values.

    A blocked table keeps ``None`` and its reason; a missing or unreadable
    report yields no sections, which the routes render as explicit blocked
    status rather than an empty success or a server error.
    """
    from server.error_analysis import ERROR_BUCKETS
    from server.metrics_v2 import METRIC_NAMES

    try:
        text = Path(ADMIN_REPORT_PATH).read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        return {}

    sections: dict[str, dict[str, dict]] = {}
    mode: str | None = None
    engine: str | None = None
    for line in text.splitlines():
        match = _ADMIN_MODE_LINE.match(line)
        if match is not None:
            mode = match.group(1).lower()
            engine = None  # the next engine header belongs to this new mode
            continue
        match = _ADMIN_ENGINE_LINE.match(line)
        if match is not None:
            if mode is None:
                continue
            engine = match.group(1)
            sections.setdefault(engine, {})[mode] = {
                "status": match.group(2).lower(),
                "tracks": int(match.group(3)),
                "values": {},
                "counts": {},
            }
            continue
        if mode is None or engine is None:
            continue
        entry = sections[engine][mode]
        if line.startswith("|"):
            cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
            if len(cells) == 5 and cells[0] in METRIC_NAMES:
                median, reason = _admin_number(cells[1])
                minimum, _ = _admin_number(cells[2])
                per_annotator = [
                    value
                    for value in (
                        _admin_number(item)[0] for item in cells[3].split(",")
                    )
                    if value is not None
                ]
                _, status_reason = _admin_number(cells[4])
                entry["values"][cells[0]] = {
                    "median": median,
                    "min": minimum,
                    "per_annotator": per_annotator,
                    "blocked": (
                        reason is not None
                        or status_reason is not None
                        or cells[4].upper().startswith("BLOCKED")
                    ),
                    "reason": reason or status_reason,
                }
        elif line.startswith("Error buckets:"):
            for item in line.split(":", 1)[1].split(","):
                name, separator, number = item.partition("=")
                name = name.strip()
                if name in ERROR_BUCKETS and separator:
                    count = number.strip()
                    entry["counts"][name] = int(count) if count.isdigit() else None

    for modes in sections.values():
        for section in modes.values():
            for name in METRIC_NAMES:
                section["values"].setdefault(
                    name,
                    {
                        "median": None,
                        "min": None,
                        "per_annotator": [],
                        "blocked": True,
                        "reason": "metric missing from benchmark report",
                    },
                )
            for name in ERROR_BUCKETS:
                if section["status"] == "blocked":
                    # A blocked run's zero counts are not measurements.
                    section["counts"][name] = None
                else:
                    section["counts"].setdefault(name, None)
    return sections


def _admin_state() -> dict:
    """Common status/reason/ordering for the two report-backed routes."""
    sections = _admin_report_sections()
    modes: list[str] = []
    for modes_by_engine in sections.values():
        for mode in modes_by_engine:
            if mode not in modes:
                modes.append(mode)
    statuses = [
        section["status"]
        for modes_by_engine in sections.values()
        for section in modes_by_engine.values()
    ]
    # Match render_report: one blocked engine makes the whole run blocked.
    status = (
        "ok"
        if sections and statuses and all(entry == "ok" for entry in statuses)
        else "blocked"
    )
    reason = None
    if status == "blocked":
        reasons = [
            value["reason"]
            for modes_by_engine in sections.values()
            for section in modes_by_engine.values()
            if section["status"] == "blocked"
            for value in section["values"].values()
            if value["reason"]
        ]
        reason = (
            reasons[0]
            if reasons
            else f"no benchmark report available at {ADMIN_REPORT_PATH}"
        )
    return {
        "status": status,
        "reason": reason,
        "source": str(ADMIN_REPORT_PATH),
        "engines": list(sections),
        "modes": modes,
        "sections": sections,
    }


def _admin_track_id(value: str) -> str:
    """Accept only plain GuitarSet-style ids, never a path fragment."""
    if (
        not _ADMIN_TRACK_ID.fullmatch(value)
        or value in {".", ".."}
        or ".." in value
    ):
        raise HTTPException(
            status_code=400,
            detail="track id must be a plain dataset identifier",
        )
    return value


def _admin_blocked_compare(track_id: str, reason: str) -> dict:
    return {
        "track_id": track_id,
        "status": "blocked",
        "reason": reason,
        "annotations": [],
        "engines": {},
    }


@app.get("/api/admin/datasets")
def admin_datasets() -> list[dict]:
    """List license facts; blocked datasets are reported, never enabled."""
    from server.datasets import DATASETS

    return [
        _admin_dataset_entry(spec)
        for spec in sorted(DATASETS.values(), key=lambda spec: spec.name)
    ]


@app.get("/api/admin/metrics")
def admin_metrics() -> dict:
    """Return the latest scored metrics table, with blocked cells kept honest."""
    state = _admin_state()
    return {
        "status": state["status"],
        "reason": state["reason"],
        "source": state["source"],
        "engines": state["engines"],
        "modes": state["modes"],
        "metrics": {
            engine: {
                mode: {
                    "status": section["status"],
                    "tracks": section["tracks"],
                    "values": section["values"],
                }
                for mode, section in modes.items()
            }
            for engine, modes in state["sections"].items()
        },
    }


@app.get("/api/admin/errors")
def admin_errors() -> dict:
    """Return error-bucket counts for each scored engine/mode table."""
    from server.error_analysis import ERROR_BUCKETS

    state = _admin_state()
    return {
        "status": state["status"],
        "reason": state["reason"],
        "source": state["source"],
        "buckets": list(ERROR_BUCKETS),
        "counts": {
            engine: {mode: dict(section["counts"]) for mode, section in modes.items()}
            for engine, modes in state["sections"].items()
        },
    }


@app.get("/api/admin/compare/{track_id:path}")
def admin_compare(track_id: str) -> dict:
    """One track's predictions vs every human annotation, read-only.

    Only cached analyses are used: a cache miss is reported as blocked, so a
    GET never triggers heavy analysis, training, download or file mutation.
    """
    track_id = _admin_track_id(track_id)
    from server import benchmark_v2, cache, engine as engine_module
    from server.error_analysis import analyse_errors
    from server.importer import import_annotations
    from server.metrics_v2 import aligned_frames, evaluate_v2, raw_symbol
    from server.tuning import TuningConfig

    root = Path(benchmark_v2.GUITARSET_ROOT)
    audio_dir = root / benchmark_v2.GUITARSET_AUDIO
    annotation_dir = root / benchmark_v2.GUITARSET_ANNOTATIONS
    suffixes = (".jams", ".lab", ".csv", ".json")
    annotation_files = [
        path
        for path in sorted(annotation_dir.rglob("*"))
        if path.is_file()
        and path.stem == track_id
        and path.suffix.lower() in suffixes
    ]
    if not annotation_files:
        return _admin_blocked_compare(
            track_id, f"GuitarSet annotations for track {track_id!r} are not installed"
        )
    wav = next(
        (
            path
            for path in sorted(audio_dir.rglob("*.wav"))
            if path.stem in {track_id, f"{track_id}_mic"}
        ),
        None,
    )

    records = []
    for path in annotation_files:
        try:
            records.extend(
                benchmark_v2._with_global_key(import_annotations(path), path)
            )
        except Exception:
            # A malformed annotation can raise KeyError/TypeError as well as
            # OSError/ValueError. Keep the diagnostic on the server and report
            # a clean blocked response rather than a 500 with a traceback.
            logger.warning("admin compare: unreadable annotation %s", path, exc_info=True)
            continue
    if not records:
        reason = (
            f"no usable annotated audio for track {track_id!r}"
            if wav is None
            else f"no usable annotation for track {track_id!r}"
        )
        return _admin_blocked_compare(track_id, reason)

    annotations = [record.model_dump(mode="json") for record in records]
    if wav is None:
        blocked = _admin_blocked_compare(
            track_id, f"no paired GuitarSet audio for track {track_id!r}"
        )
        blocked["annotations"] = annotations
        return blocked

    config = TuningConfig()
    factories = {
        "legacy": (engine_module.get_engine, "1"),
        "nnls_v2": (benchmark_v2.NNLSV2Engine, "2"),
    }
    engines: dict[str, dict] = {}
    for name, (factory, fallback_version) in factories.items():
        engine_id = name
        version = fallback_version
        try:
            instance = factory()
            engine_id = getattr(instance, "name", name)
            version = getattr(instance, "engine_version", fallback_version)
            key = cache.cache_key(wav, engine_id, version, config)
            result = cache.read_cached(key)
            if result is None:
                engines[name] = {
                    "status": "blocked",
                    "reason": "no cached analysis for this track",
                    "engine": engine_id,
                    "engine_version": version,
                    "segments": [],
                    "timeline": [],
                    "metrics": None,
                    "errors": {},
                }
                continue
            report = evaluate_v2(
                result.segments, records, "intermediate", predicted_key=result.key
            )
            timeline = [
                {
                    "annotator_id": record.annotator_id,
                    "frames": [
                        {
                            "start": frame.start,
                            "end": frame.end,
                            "predicted": raw_symbol(frame.predicted)
                            if frame.predicted
                            else None,
                            "annotated": raw_symbol(frame.annotated)
                            if frame.annotated
                            else None,
                        }
                        for frame in aligned_frames(result.segments, record)
                    ],
                }
                for record in records
            ]
            engines[name] = {
                "status": "ok",
                "reason": None,
                "engine": engine_id,
                "engine_version": version,
                "segments": [
                    segment.model_dump(mode="json") for segment in result.segments
                ],
                "key": result.key,
                "timeline": timeline,
                "metrics": report.model_dump(mode="json"),
                "errors": analyse_errors(
                    result.segments, records, predicted_key=result.key
                ),
            }
        except Exception:
            # Internal details belong in the server log, never in an API
            # response available to an unauthenticated local client.
            logger.exception("admin compare: %s engine failed", name)
            engines[name] = {
                "status": "blocked",
                "reason": "comparison unavailable",
                "engine": engine_id,
                "engine_version": version,
                "segments": [],
                "timeline": [],
                "metrics": None,
                "errors": {},
            }

    # One blocked engine blocks the whole comparison, matching the report
    # routes. The top-level reason names each engine's actual failure.
    blocked = [
        f"{name}: {item['reason']}"
        for name, item in engines.items()
        if item["status"] != "ok"
    ]
    all_ok = bool(engines) and not blocked
    return {
        "track_id": track_id,
        "status": "ok" if all_ok else "blocked",
        "reason": (
            None
            if all_ok
            else "; ".join(blocked) or "no engines available for this track"
        ),
        "annotations": annotations,
        "engines": engines,
    }
