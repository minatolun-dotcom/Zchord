import math

import pytest

from scripts.nnls_solver_gate import median_of, passes_gate, solver_metrics


def test_median_of_ignores_non_numeric_values():
    rows = [
        {"transition_recall": 0.8},
        {"transition_recall": None},
        {"false_changes_per_minute": 12.0},
    ]
    assert median_of(rows, "transition_recall") == 0.8
    assert median_of(rows, "false_changes_per_minute") == 12.0


def test_passes_gate_requires_no_regression_in_any_direction():
    exact = {
        "raw": 0.1,
        "recall": 0.8,
        "false": 10.0,
        "key": 0.7,
        "normalized_key": 3 / 9,
    }
    assert passes_gate({"scipy": exact, "batched": dict(exact)}) is True
    for name in ("raw", "recall", "key", "normalized_key"):
        worse = dict(exact)
        worse[name] = exact[name] - 0.01
        assert passes_gate({"scipy": exact, "batched": worse}) is False
    worse_false = dict(exact, false=10.1)
    assert passes_gate({"scipy": exact, "batched": worse_false}) is False


def test_passes_gate_rejects_blocked_and_non_finite_metrics():
    exact = {
        "raw": 0.1,
        "recall": 0.8,
        "false": 10.0,
        "key": 0.7,
        "normalized_key": 3 / 9,
    }
    missing = dict(exact, key=None)
    assert passes_gate({"scipy": exact, "batched": missing}) is False
    nan = dict(exact, recall=math.nan)
    assert passes_gate({"scipy": exact, "batched": nan}) is False


def test_solver_metrics_returns_both_solvers(monkeypatch):
    import scripts.nnls_solver_gate as gate

    class StubReport:
        per_annotator = [
            {
                "raw_vocabulary_accuracy": 0.1,
                "transition_recall": 0.8,
                "false_changes_per_minute": 10.0,
                "key_accuracy": 1.0,
            }
        ]

    monkeypatch.setattr(gate, "_evaluate", lambda *args, **kwargs: StubReport())
    monkeypatch.setattr(gate, "_analyze", lambda *args, **kwargs: object())
    monkeypatch.setattr(
        gate,
        "_records",
        lambda paths: [type("Stub", (), {"metadata": {}})()],
    )
    result = solver_metrics([("a.wav", ["a.jams"])], factor=1)
    assert set(result) == {"scipy", "batched"}
    assert result["scipy"]["raw"] == 0.1
