from enum import Enum

from pydantic import BaseModel, ConfigDict


class Status(str, Enum):
    QUEUED = "queued"
    PROCESSING = "processing"
    READY = "ready"
    FAILED = "failed"


class ChordSegment(BaseModel):
    model_config = ConfigDict(extra="forbid")

    start: float
    end: float
    chord: str
    confidence: float


class SongMeta(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    title: str
    source: str
    status: Status
    error: str | None = None
    duration: float | None = None


class AnalysisResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    segments: list[ChordSegment]
    instrument: str
    model: str
    bpm: float | None = None


class SearchResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    title: str
    channel: str
    duration: float
    thumbnail: str
    url: str
