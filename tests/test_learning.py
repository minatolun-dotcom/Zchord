"""Train-split-only parameter fitting and versioned fingerprints."""

import hashlib
import json
from dataclasses import asdict
from pathlib import Path

import pytest

from server.importer import AnnotationRecord
from server.learning import FittedParameters, fit_parameters
from server.schemas import ChordSegment
from server.splits import DEFAULT_SPLITS_DIR, load_splits
from server.tuning import TuningConfig

MANIFEST = load_splits(DEFAULT_SPLITS_DIR)
TRAIN_IDS = MANIFEST.train[:3]


def _record(
    track_id: str,
    chords: list[str] | None = None,
    *,
    annotator: str = "A1",
    confidences: list[float] | None = None,
) -> AnnotationRecord:
    chords = chords or ["C"]
    values = confidences or [1.0] * len(chords)
    segments = [
        ChordSegment(start=index, end=index + 1, chord=chord, confidence=confidence)
        for index, (chord, confidence) in enumerate(zip(chords, values))
    ]
    return AnnotationRecord(
        track_id=track_id,
        source_path=Path("data/guitarset/annotations") / f"{track_id}.jams",
        annotator_id=annotator,
        source_format="jams",
        original_label=" | ".join(chords),
        normalized=" | ".join(chords),
        segments=segments,
        metadata={},
        license="CC BY 4.0",
    )


# --- pinned brief test ------------------------------------------------------


def test_fit_refuses_test_split_tracks():
    path = DEFAULT_SPLITS_DIR
    manifest = load_splits(path)
    with pytest.raises(ValueError, match="test split"):
        fit_parameters([_record(manifest.test[0])], TuningConfig())


def test_fit_refuses_mixed_train_and_test_records():
    with pytest.raises(ValueError, match="test split"):
        fit_parameters(
            [_record(TRAIN_IDS[0], ["C"]), _record(MANIFEST.test[1], ["C"])],
            TuningConfig(),
        )


def test_fit_refuses_validation_split_tracks():
    with pytest.raises(ValueError, match="validation split"):
        fit_parameters([_record(MANIFEST.validation[0])], TuningConfig())


def test_fit_refuses_unknown_track():
    with pytest.raises(ValueError, match="train split"):
        fit_parameters([_record("track-not-in-any-manifest")], TuningConfig())


def test_fit_refuses_empty_training_set():
    with pytest.raises(ValueError, match="no training records"):
        fit_parameters([], TuningConfig())


# --- fitted values ----------------------------------------------------------


def test_fit_self_transition_uses_annotated_chord_continuations():
    fitted = fit_parameters(
        [
            _record(TRAIN_IDS[0], ["C", "C", "C"]),
            _record(TRAIN_IDS[1], ["C", "G"]),
        ],
        TuningConfig(),
    )
    # 2 continuations + 1 change, with a weight-2 prior at the 0.95 default.
    assert fitted.self_transition == pytest.approx((2 + 2 * 0.95) / (3 + 2))


def test_fit_nnls_sparsity_follows_annotated_silence_share():
    fitted = fit_parameters(
        [_record(TRAIN_IDS[0], ["N", "C", "C", "C"])], TuningConfig()
    )
    # 25% silent annotated time maps linearly from 0.0 (all chords) to 0.25.
    assert fitted.nnls_sparsity == pytest.approx(0.25 * 0.25)


def test_fit_confidence_margin_comes_from_annotator_confidence():
    fitted = fit_parameters(
        [_record(TRAIN_IDS[0], ["C", "G", "Am"], confidences=[1.0, 0.6, 0.8])],
        TuningConfig(),
    )
    assert fitted.confidence_margin == pytest.approx(0.4)


def test_fit_is_deterministic_and_order_independent():
    first = _record(TRAIN_IDS[0], ["C", "C", "G"], confidences=[1.0, 0.9, 0.7])
    second = _record(TRAIN_IDS[1], ["Am", "N"], confidences=[0.8, 1.0])
    forward = fit_parameters([first, second], TuningConfig())
    reverse = fit_parameters([second, first], TuningConfig())
    assert isinstance(forward, FittedParameters)
    assert forward == reverse
    assert forward.fingerprint == reverse.fingerprint


def test_applied_config_carries_fitted_values_without_mutating_base():
    base = TuningConfig()
    fitted = fit_parameters([_record(TRAIN_IDS[0], ["C", "C"])], base)
    config = fitted.applied_config()
    assert config.nnls_sparsity == fitted.nnls_sparsity
    assert config.self_transition == fitted.self_transition
    assert config.min_duration_s == base.min_duration_s
    assert base == TuningConfig()


# --- fingerprint contract ---------------------------------------------------


def test_fingerprint_is_sha256_of_knob_set_plus_fitted_values():
    base = TuningConfig()
    fitted = fit_parameters([_record(TRAIN_IDS[0], ["C", "C"])], base)
    payload = {
        "config": asdict(base),
        "fitted": {
            "nnls_sparsity": fitted.nnls_sparsity,
            "self_transition": fitted.self_transition,
            "confidence_margin": fitted.confidence_margin,
        },
    }
    expected = hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    assert fitted.fingerprint == expected
    assert len(fitted.fingerprint) == 64


def test_fingerprint_changes_with_knob_set():
    records = [_record(TRAIN_IDS[0], ["C", "C"])]
    first = fit_parameters(records, TuningConfig())
    second = fit_parameters(records, TuningConfig(nnls_sparsity=0.02))
    assert first.fingerprint != second.fingerprint


def test_fingerprint_changes_with_fitted_values():
    first = fit_parameters([_record(TRAIN_IDS[0], ["C", "C"])], TuningConfig())
    second = fit_parameters([_record(TRAIN_IDS[1], ["C", "G"])], TuningConfig())
    assert first.fingerprint != second.fingerprint
