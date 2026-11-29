"""Chord engine seam: a protocol plus a selectable factory.

``REA_CHORD_ENGINE`` is read once when this module is imported (i.e. at server
import) and applies to new analyses only. Stored analyses keep their own engine
identity in ``AnalysisResult.engine`` and are never silently re-analysed.
"""

from __future__ import annotations

import os
import statistics

from pathlib import Path
from typing import Callable, Protocol, runtime_checkable

from server import align, features, key, meter, recognizer
from server.schemas import AnalysisResult
from server.tuning import TuningConfig

# Analysis identity recorded on every stored result.
INSTRUMENT = "guitar"
MODEL = "baseline"


@runtime_checkable
class EngineProtocol(Protocol):
    """Minimal contract every chord engine must satisfy."""

    name: str

    def analyze(self, wav_path: Path) -> AnalysisResult:
        """Analyse a mono WAV and return a persist-ready result."""
        ...


def _bpm_from_beats(beats: list[float]) -> float | None:
    """Estimate tempo from the median gap between consecutive beats."""
    gaps = [
        later - earlier
        for earlier, later in zip(beats, beats[1:])
        if later > earlier
    ]
    if not gaps:
        return None
    return round(60 / statistics.median(gaps), 1)


class LegacyEngine:
    """The v1 recognizer/align pipeline, wrapped without behaviour changes."""

    name = "legacy"

    def _detect_key(self, wav_path: Path) -> tuple[str | None, list | None]:
        """Return ``(key, key_regions)`` from the longest detected region.

        The cheaper chroma path regressed per-annotator key accuracy on real
        GuitarSet audio (2/9 vs 3/9 in the gate sample), so the accurate NNLS
        path is retained. No key is fabricated without evidence.
        """
        try:
            feature_set = features.compute_features(Path(wav_path), TuningConfig())
            regions = key.estimate_key_regions(feature_set, TuningConfig())
            key_name = (
                max(regions, key=lambda region: region.end - region.start).key
                if regions
                else None
            )
            return key_name, regions or None
        except Exception:
            return None, None

    def analyze(self, wav_path: Path) -> AnalysisResult:
        # Call through the modules (not copied names) so the existing
        # monkeypatch-based tests that stub these functions keep working.
        audio = recognizer.load_audio(Path(wav_path))
        chroma, times = recognizer.compute_chroma(audio)
        frames = recognizer.predict_chords(Path(wav_path), chroma, times)
        beats = align.beat_grid(Path(wav_path))
        segments = align.snap_segments(frames, beats)
        detected_key, key_regions = self._detect_key(Path(wav_path))
        return AnalysisResult(
            segments=segments,
            instrument=INSTRUMENT,
            model=MODEL,
            bpm=_bpm_from_beats(beats),
            engine=self.name,
            key=detected_key,
            key_regions=key_regions,
            meter=meter.estimate_meter(beats, segments),
        )


# Read the flag exactly once, at import time. Later changes to the environment
# do not affect which engine new analyses use.
_ENGINE_NAME = os.environ.get("REA_CHORD_ENGINE", "legacy")


def _nnls_v2_factory() -> EngineProtocol:
    """Build the opt-in v2 engine for ``REA_CHORD_ENGINE=nnls_v2``.

    Imported lazily because ``server.benchmark_v2`` imports this module at
    module load; importing it here as well would create an import cycle. The
    v2 stages are the same already-tested ones the benchmark compares.
    """
    from server.benchmark_v2 import NNLSV2Engine

    return NNLSV2Engine()


def _btc_factory() -> EngineProtocol:
    """Build the opt-in BTC engine for ``REA_CHORD_ENGINE=btc``.

    Imported lazily because ``server.btc_engine`` consumes this module (for
    ``_bpm_from_beats``) and pulls in torch; importing it here at module load
    would make the default engine depend on torch at import time.
    """
    from server.btc_engine import BTCEngine

    return BTCEngine()


def _hybrid_factory() -> EngineProtocol:
    """Build the opt-in hybrid engine (BTC labels on v2 boundaries)."""
    from server.hybrid_engine import HybridEngine

    return HybridEngine()


def _learned_factory() -> EngineProtocol:
    """Build the opt-in locally trained engine (no torch import at startup)."""
    from server.learned_engine import LearnedEngine

    return LearnedEngine()


_ENGINE_FACTORIES: dict[str, Callable[[], EngineProtocol]] = {
    "legacy": LegacyEngine,
    "nnls_v2": _nnls_v2_factory,
    "btc": _btc_factory,
    "hybrid": _hybrid_factory,
    "learned": _learned_factory,
}


def get_engine() -> EngineProtocol:
    """Return the engine selected at import time for new analyses."""
    try:
        factory = _ENGINE_FACTORIES[_ENGINE_NAME]
    except KeyError:
        raise ValueError(
            f"unknown chord engine {_ENGINE_NAME!r}; "
            f"expected one of {sorted(_ENGINE_FACTORIES)}"
        ) from None
    return factory()
