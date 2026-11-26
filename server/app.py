import os
import secrets
from contextlib import asynccontextmanager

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
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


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
