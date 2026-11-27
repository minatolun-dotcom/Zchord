from enum import Enum

from pydantic import BaseModel, ConfigDict

from server.key import KeyRegion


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
    # Genuine inversion in advanced mode; absent in older stored analyses.
    bass: str | None = None


class MeterInfo(BaseModel):
    """Detected time signature and bar boundaries; honest, nullable.

    ``signature`` is a ``"n/m"`` label, ``confidence`` is the bounded
    change-alignment score and ``bar_times`` lists detected bar starts.
    """

    signature: str
    confidence: float
    bar_times: list[float]


class SongMeta(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    title: str
    source: str
    status: Status
    error: str | None = None
    duration: float | None = None
    # Coarse, honest analysis progress for polling UIs. Bounded 0..1; the stage
    # names what the backend is doing, not a percentage of audio processed.
    progress: float | None = None
    progress_stage: str | None = None


class AnalysisResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    segments: list[ChordSegment]
    instrument: str
    model: str
    bpm: float | None = None
    # Recorded at analysis time so a stored timeline keeps its engine identity
    # and is never silently re-analysed when the feature flag changes. Old JSON
    # without these fields still parses as the legacy v1 engine.
    engine: str = "legacy"
    engine_version: str = "1"
    # Rich v2 evidence kept for view-time mode mapping and benchmarking. Every
    # field defaults to None so v1 analysis files remain valid.
    key: str | None = None
    key_regions: list[KeyRegion] | None = None
    # Per-segment match strengths, aligned with ``segments``. Bounded scores,
    # never probabilities or percentages.
    match_strength: list[float] | None = None
    # Detected time signature and bar boundaries; None when there is no
    # evidence (never a fabricated default). Older stored analyses lack it and
    # still validate.
    meter: MeterInfo | None = None


class SearchResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    title: str
    channel: str
    duration: float
    thumbnail: str
    url: str
