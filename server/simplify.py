"""Canonical nine-quality chord reduction.

Chord.ai collapses hundreds of written chord qualities into nine display
qualities per root: major, minor, dim, aug, sus2, sus4, 7, maj7 and m7.
The reduction table here is our own implementation of that mapping; the
62 written-quality tokens and their targets were recovered from the app's
public label-reduction metadata. No proprietary code, weights or data files
are shipped.

Scoring folds roots to pitch classes so enharmonic spellings compare equal.
Display uses a canonical spelling table with flats where Chord.ai uses them.
"""

from __future__ import annotations

import re

from server.theory import ROOT_PITCH, SILENCE_LABELS

CANONICAL_ROOTS: tuple[str, ...] = (
    "C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B",
)

SIMPLIFIED_QUALITIES: tuple[str, ...] = (
    "", "m", "7", "M7", "dim", "aug", "sus2", "sus4", "m7",
)

_ROOT_RE = re.compile(r"^([A-Ga-g][#b]?)(.*)$", re.DOTALL)

# Written suffix -> recovered 62-token vocabulary. Longest aliases win, and
# case is significant for the major-seventh family ("M7" is not "m7").
_TOKEN_ALIASES: dict[str, tuple[str, ...]] = {
    "min7add11": ("min7add11", "m7add11"),
    "min7add13": ("min7add13", "m7add13"),
    "minM13": ("minM13", "mM13"),
    "minM11": ("minM11", "mM11"),
    "minM9": ("minM9", "mM9"),
    "minM7": ("minM7", "mM7"),
    "minadd#11": ("minadd#11", "madd#11"),
    "minadd11": ("minadd11", "madd11"),
    "minadd9": ("minadd9", "madd9"),
    "min7b9": ("min7b9", "m7b9"),
    "min7b5": ("min7b5", "m7b5"),
    "min9b5": ("min9b5", "m9b5"),
    "min69": ("min69", "m69"),
    "min11": ("min11", "m11"),
    "min13": ("min13", "m13"),
    "min9": ("min9", "m9"),
    "min6": ("min6", "m6"),
    "min7": ("min7", "m7"),
    "min": ("min", "m", "minor", "-"),
    "M7sus2": ("M7sus2",),
    "M7sus4": ("M7sus4",),
    "M7b5": ("M7b5",),
    "M7#5": ("M7#5",),
    "M7": ("M7", "maj7", "Δ7", "Δ"),
    "M9": ("M9", "maj9"),
    "M11": ("M11", "maj11"),
    "M13": ("M13", "maj13"),
    "7sus2": ("7sus2",),
    "7sus4": ("7sus4",),
    "7addb13": ("7addb13",),
    "7add#11": ("7add#11",),
    "7add11": ("7add11",),
    "7add13": ("7add13",),
    "7b9": ("7b9",),
    "7#9": ("7#9",),
    "7b5": ("7b5",),
    "7#5": ("7#5",),
    "7": ("7", "dom7", "dom"),
    "6sus2": ("6sus2",),
    "6sus4": ("6sus4",),
    "9sus4": ("9sus4",),
    "9b5": ("9b5",),
    "9#5": ("9#5",),
    "9": ("9",),
    "11": ("11",),
    "13#5": ("13#5",),
    "13b5": ("13b5",),
    "13b9": ("13b9",),
    "13": ("13",),
    "69": ("69",),
    "6": ("6",),
    "add#11": ("add#11",),
    "add11": ("add11",),
    "add9": ("add9",),
    "dim7": ("dim7", "o7", "°7"),
    "dim": ("dim", "o", "°"),
    "aug": ("aug", "+"),
    "sus2": ("sus2", "2"),
    "sus4": ("sus4", "4"),
    "5": ("5",),
    "-5": ("-5",),
    "maj": ("maj", "M", ""),
}

_ALIAS_TO_TOKEN: tuple[tuple[str, str], ...] = tuple(
    sorted(
        (
            (alias, token)
            for token, aliases in _TOKEN_ALIASES.items()
            for alias in aliases
        ),
        key=lambda pair: -len(pair[0]),
    )
)

_REDUCED: dict[str, str] = {
    "maj": "", "min": "m", "dim": "dim", "aug": "aug",
    "sus2": "sus2", "sus4": "sus4", "min7": "m7", "min7b5": "dim",
    "7": "7", "6": "", "min6": "m", "M7": "M7", "add9": "",
    "dim7": "dim", "5": "", "-5": "", "7#5": "aug", "7b5": "7",
    "7b9": "7", "7#9": "7", "minM7": "m", "7sus2": "sus2",
    "7sus4": "sus4", "min9": "m7", "9": "7", "M9": "M7", "11": "7",
    "add11": "", "minadd9": "m", "13": "7", "minadd11": "m",
    "add#11": "", "minadd#11": "m", "6sus2": "sus2", "6sus4": "sus4",
    "69": "", "min69": "m", "M7sus2": "sus2", "M7sus4": "sus4",
    "min7add11": "m7", "7add11": "7", "7add#11": "7", "7addb13": "7",
    "min7add13": "m7", "7add13": "7", "M7b5": "M7", "M7#5": "aug",
    "minM9": "m", "9sus4": "sus4", "min9b5": "dim", "min7b9": "m7",
    "9b5": "7", "9#5": "aug", "M11": "M7", "min11": "m7",
    "minM11": "m", "M13": "M7", "min13": "m7", "minM13": "m",
    "13#5": "aug", "13b5": "7", "13b9": "7",
}


def _clean_suffix(suffix: str) -> str:
    text = suffix.strip().replace("♯", "#").replace("♭", "b")
    text = re.sub(r"\([^)]*\)", "", text)
    return re.sub(r"\s+", "", text).lstrip(": _").strip()


def _token(text: str) -> str | None:
    for alias, token in _ALIAS_TO_TOKEN:
        if text == alias:
            return token
    return None


def reduce_quality(raw_suffix: str) -> str:
    """Fold a written quality suffix to one of ``SIMPLIFIED_QUALITIES``."""
    text = _clean_suffix(raw_suffix)
    if text.startswith("-") and len(text) > 1:
        text = text[1:]
    token = _token(text)
    if token is None:
        return "N"
    return _REDUCED[token]


def _split(symbol: str) -> tuple[int, str] | None:
    text = (symbol or "").strip().replace("♯", "#").replace("♭", "b")
    if not text or text.upper() in SILENCE_LABELS:
        return None
    match = _ROOT_RE.match(text.split("/", 1)[0])
    if match is None:
        return None
    root = match.group(1)[0].upper() + match.group(1)[1:]
    if root not in ROOT_PITCH:
        return None
    quality = reduce_quality(match.group(2))
    if quality == "N":
        return None
    return ROOT_PITCH[root], quality


def simplify_symbol(symbol: str) -> str:
    """Return a canonical nine-quality symbol, or ``"N"`` for unknown input."""
    parts = _split(symbol)
    if parts is None:
        return "N"
    pitch_class, quality = parts
    return CANONICAL_ROOTS[pitch_class] + quality


def fold_symbol(symbol: str) -> tuple[int, str] | None:
    """Return ``(pitch_class, quality)`` for scoring; ``None`` for silence."""
    return _split(symbol)
