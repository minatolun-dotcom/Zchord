"""Tests for assert_golden in scripts/verify_browser.py."""

import pytest

from scripts.verify_browser import assert_golden

GOLDEN = {"symbols": ["C", "G"], "key": "C", "bpm": 120.0, "meter": "4/4"}
RESULT = {"symbols": ["C", "G"], "key": "C", "bpm": 120.0, "meter": "4/4"}


def test_assert_golden_prints_four_lines_and_passes(capsys):
    assert assert_golden(RESULT, GOLDEN, []) is None
    out = capsys.readouterr().out.splitlines()
    assert len(out) == 4
    assert out[0] == "api requests: []"
    assert out[1] == "steps: 2 (golden 2)"
    assert out[2] == "symbols match golden: True"
    assert out[3] == "key / bpm / meter: C / 120.0 / 4/4"


def test_assert_golden_rejects_api_requests():
    with pytest.raises(AssertionError, match="made an /api request"):
        assert_golden(RESULT, GOLDEN, ["http://x/api/analyze"])


def test_assert_golden_rejects_symbol_mismatch():
    result = {**RESULT, "symbols": ["C", "F"]}
    with pytest.raises(AssertionError, match="symbol parity with golden failed"):
        assert_golden(result, GOLDEN, [])
