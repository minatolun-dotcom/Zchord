import json
from pathlib import Path

import pytest

from server.simplify import (
    CANONICAL_ROOTS,
    fold_symbol,
    reduce_quality,
    simplify_symbol,
)

CASES = json.loads(
    (Path(__file__).parent / "fixtures" / "simplify_cases.json").read_text(
        encoding="utf-8"
    )
)


@pytest.mark.parametrize("raw,expected", CASES)
def test_simplify_symbol_matches_shared_fixture(raw, expected):
    assert simplify_symbol(raw) == expected


def test_fold_symbol_is_pitch_class_based():
    assert fold_symbol("Gb") == fold_symbol("F#")
    assert fold_symbol("C9") == fold_symbol("C7")
    assert fold_symbol("X") is None


def test_canonical_roots_use_flat_spelling():
    assert CANONICAL_ROOTS[3] == "Eb" and CANONICAL_ROOTS[8] == "Ab"


def test_reduce_quality_rejects_unknown():
    assert reduce_quality("bogus") == "N"
