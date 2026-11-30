import pytest

from scripts.nnls_solver_gate import median_of, solver_metrics


def test_median_of_ignores_non_numeric_values():
    rows = [
        {"transition_recall": 0.8},
        {"transition_recall": None},
        {"false_changes_per_minute": 12.0},
    ]
    assert median_of(rows, "transition_recall") == 0.8
    assert median_of(rows, "false_changes_per_minute") == 12.0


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
    monkeypatch.setattr(gate, "_records", lambda paths: [object()])
    result = solver_metrics([("a.wav", ["a.jams"])], factor=1)
    assert set(result) == {"scipy", "batched"}
    assert result["scipy"]["raw"] == 0.1
