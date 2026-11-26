"""Fit engine parameters on the GuitarSet train split only.

"Training" in this migration is parameter fitting, not neural training: only
``nnls_sparsity``, the decoder's self-transition prior and a confidence margin
are estimated from human annotations. The artifact is a versioned knob set plus
these fitted values, identified by a SHA-256 fingerprint. No weights are
bundled, no LLM judgment is a label, and the held-out test split is refused as
input before any statistic is computed.

The objectives are deliberately small and explainable, because annotation
records carry no audio or decoder output:

* self-transition is the smoothed rate at which consecutive annotated segments
  keep the same chord (a Laplace-style prior around the base knob);
* NNLS sparsity is a linear prior on the annotated silence fraction, since a
  silent annotation needs more note suppression than a densely chorded one;
* the confidence margin is one minus the lower decile of the annotators' own
  confidence values. GuitarSet's all-1.0 confidences therefore fit 0.0 — no
  stricter threshold is invented where the annotations express no uncertainty.

These are train-split priors, not audio-trained optima and not calibrated
probabilities. Applying fitted values to production decoding remains an explicit
later decision.
"""

from __future__ import annotations

import hashlib
import json
from collections import defaultdict
from dataclasses import asdict, dataclass, replace

from server.importer import AnnotationRecord
from server.splits import DEFAULT_SPLITS_DIR, load_splits
from server.tuning import TuningConfig

PRIOR_WEIGHT = 2.0
SPARSITY_WHEN_CHORD = 0.0
SPARSITY_WHEN_SILENT = 0.25
CONFIDENCE_QUANTILE = 0.1
_MAX_SPARSITY = 0.9
_MIN_TRANSITION = 1e-6


@dataclass(frozen=True)
class FittedParameters:
    """A versioned knob set plus fitted values; no model weights are stored."""

    config: TuningConfig
    nnls_sparsity: float
    self_transition: float
    confidence_margin: float
    fingerprint: str

    def applied_config(self) -> TuningConfig:
        """Return a copy of the knob set with the fitted engine values applied."""
        return replace(
            self.config,
            nnls_sparsity=self.nnls_sparsity,
            self_transition=self.self_transition,
        )


def fit_parameters(
    train_records: list[AnnotationRecord], base: TuningConfig
) -> FittedParameters:
    """Fit sparsity, transition prior and confidence margin from train records.

    Every record's track id is checked against the committed manifests before
    any statistic is computed. Test tracks are always refused; validation and
    unknown tracks are refused too, because fitting belongs to the train split.
    """
    manifest = load_splits(DEFAULT_SPLITS_DIR)
    ordered = sorted(train_records, key=lambda record: (record.track_id, record.annotator_id))
    for record in ordered:
        track_id = record.track_id
        if track_id in manifest.test:
            raise ValueError(
                f"track {track_id!r} is in test split; fitting on held-out data is forbidden"
            )
        if track_id in manifest.validation:
            raise ValueError(
                f"track {track_id!r} is in validation split; fit on train split only"
            )
        if track_id not in manifest.train:
            raise ValueError(f"track {track_id!r} is not in train split")
    if not ordered:
        raise ValueError("no training records supplied for fitting")

    streams: dict[tuple[str, str], list] = defaultdict(list)
    for record in ordered:
        streams[(record.track_id, record.annotator_id)].extend(record.segments)

    continuations = changes = 0
    total_duration = silent_duration = 0.0
    confidences: list[float] = []
    for segments in streams.values():
        ordered_segments = sorted(segments, key=lambda segment: (segment.start, segment.end))
        for previous, following in zip(ordered_segments, ordered_segments[1:]):
            if previous.chord == following.chord:
                continuations += 1
            else:
                changes += 1
        for segment in ordered_segments:
            duration = max(0.0, segment.end - segment.start)
            total_duration += duration
            if segment.chord == "N":
                silent_duration += duration
            confidences.append(float(segment.confidence))

    pairs = continuations + changes
    self_transition = (
        (continuations + PRIOR_WEIGHT * base.self_transition) / (pairs + PRIOR_WEIGHT)
        if pairs
        else base.self_transition
    )
    self_transition = min(1.0, max(_MIN_TRANSITION, self_transition))

    silence_share = silent_duration / total_duration if total_duration > 0 else 0.0
    nnls_sparsity = SPARSITY_WHEN_CHORD + silence_share * (
        SPARSITY_WHEN_SILENT - SPARSITY_WHEN_CHORD
    )
    nnls_sparsity = min(_MAX_SPARSITY, max(0.0, nnls_sparsity))

    if confidences:
        ordered_confidences = sorted(confidences)
        index = min(
            len(ordered_confidences) - 1,
            max(0, int(CONFIDENCE_QUANTILE * (len(ordered_confidences) - 1))),
        )
        confidence_margin = min(1.0, max(0.0, 1.0 - ordered_confidences[index]))
    else:
        confidence_margin = 0.0

    payload = {
        "config": asdict(base),
        "fitted": {
            "nnls_sparsity": nnls_sparsity,
            "self_transition": self_transition,
            "confidence_margin": confidence_margin,
        },
    }
    fingerprint = hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    return FittedParameters(
        config=base,
        nnls_sparsity=nnls_sparsity,
        self_transition=self_transition,
        confidence_margin=confidence_margin,
        fingerprint=fingerprint,
    )
