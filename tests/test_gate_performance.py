import pytest

from scripts.gate_performance import median_metric, sample_pairs


def test_median_metric_uses_only_numeric_values():
    rows = [
        {"transition_recall": 0.8, "false_changes_per_minute": 10.0},
        {"transition_recall": None, "false_changes_per_minute": 12.0},
        {"false_changes_per_minute": 14.0},
    ]
    assert median_metric(rows, "transition_recall") == 0.8
    assert median_metric(rows, "false_changes_per_minute") == 12.0


def test_sample_pairs_is_deterministic():
    pairs = [(str(index), [index]) for index in range(20)]
    first = sample_pairs(pairs, count=4, step=5)
    second = sample_pairs(pairs, count=4, step=5)
    assert first == second == [pairs[0], pairs[5], pairs[10], pairs[15]]
