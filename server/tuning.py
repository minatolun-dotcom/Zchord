"""Versioned, explicit analysis knobs for the v2 chord engine.

Every run records this whole set; no knob is inferred from evaluation data.
``version`` is bumped whenever a knob's meaning or default changes, so cached
analyses and fitted parameters can be invalidated deterministically.
"""

from __future__ import annotations

from dataclasses import dataclass

DISPLAY_MODES = ("beginner", "intermediate", "advanced")


@dataclass(frozen=True)
class TuningConfig:
    """All controlled tuning parameters, with their documented defaults."""

    nnls_sparsity: float = 0.05
    nnls_decimate: int = 2
    min_duration_s: float = 0.1
    self_transition: float = 0.95
    beat_tolerance_s: float = 0.12
    beat_snap_fraction: float = 0.25
    meter_beats: int = 4
    vocabulary_mode: str = "advanced"
    hpss: bool = False
    version: int = 3

    def __post_init__(self) -> None:
        if not 0.0 <= self.nnls_sparsity < 1.0:
            raise ValueError("nnls_sparsity must be in [0, 1)")
        if not 1 <= self.nnls_decimate <= 16:
            raise ValueError("nnls_decimate must be in [1, 16]")
        if self.min_duration_s < 0.0:
            raise ValueError("min_duration_s must be non-negative")
        if not 0.0 < self.self_transition <= 1.0:
            raise ValueError("self_transition must be in (0, 1]")
        if self.beat_tolerance_s < 0.0:
            raise ValueError("beat_tolerance_s must be non-negative")
        if not 0.0 <= self.beat_snap_fraction <= 0.5:
            raise ValueError("beat_snap_fraction must be in [0, 0.5]")
        if self.meter_beats < 1:
            raise ValueError("meter_beats must be at least 1")
        if self.vocabulary_mode not in DISPLAY_MODES:
            raise ValueError(f"unknown vocabulary_mode {self.vocabulary_mode!r}")
        if self.version < 1:
            raise ValueError("version must be at least 1")
