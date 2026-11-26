"""Chord vocabulary, label normalization and guitar voicing generation.

All notes are generated from pitch classes; no external chord dictionary is used.
Chord-note names use the canonical sharp spelling so they always match the names
returned by :func:`note_at_fret`.
"""

import re

SUPPORTED_QUALITIES: tuple[str, ...] = (
    "",
    "m",
    "7",
    "maj7",
    "m7",
    "sus2",
    "sus4",
    "dim",
    "aug",
    "add9",
)

INTERVALS: dict[str, tuple[int, ...]] = {
    "": (0, 4, 7),
    "m": (0, 3, 7),
    "7": (0, 4, 7, 10),
    "maj7": (0, 4, 7, 11),
    "m7": (0, 3, 7, 10),
    "sus2": (0, 2, 7),
    "sus4": (0, 5, 7),
    "dim": (0, 3, 6),
    "aug": (0, 4, 8),
    "add9": (0, 4, 7, 14),
}

DEFAULT_TUNING = "E2,A2,D3,G3,B3,E4"

PITCH_NAMES = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")

ROOT_PITCH: dict[str, int] = {
    "C": 0,
    "B#": 0,
    "C#": 1,
    "Db": 1,
    "D": 2,
    "D#": 3,
    "Eb": 3,
    "E": 4,
    "Fb": 4,
    "F": 5,
    "E#": 5,
    "F#": 6,
    "Gb": 6,
    "G": 7,
    "G#": 8,
    "Ab": 8,
    "A": 9,
    "A#": 10,
    "Bb": 10,
    "B": 11,
    "Cb": 11,
}

SILENCE_LABELS = frozenset({"N", "NC", "X", "-", "NONE", "NO CHORD", "SILENCE"})

_ROOT_RE = re.compile(r"^([A-Ga-g][#b]?)(.*)$", re.DOTALL)
_PITCH_RE = re.compile(r"^([A-Ga-g][#b]?)")

# Scale-degree interpretation of parenthesized (MIREX-style) labels: 1=root,
# 3=major third, 5=fifth, b3=minor third, b7=dominant seventh, etc.
_MIREX_QUALITY: dict[frozenset[str], str] = {
    frozenset({"1", "3", "5"}): "",
    frozenset({"1", "b3", "5"}): "m",
    frozenset({"1", "3", "5", "b7"}): "7",
    frozenset({"1", "3", "5", "7"}): "maj7",
    frozenset({"1", "b3", "5", "b7"}): "m7",
    frozenset({"1", "2", "5"}): "sus2",
    frozenset({"1", "4", "5"}): "sus4",
    frozenset({"1", "b3", "b5"}): "dim",
    frozenset({"1", "3", "#5"}): "aug",
    frozenset({"1", "3", "5", "9"}): "add9",
}

# A parenthesized group is a degree list only when every token is a degree and
# the root degree "1" is present; "(b9)", "(#11)" and "(no3)" are alterations.
_DEGREE_TOKENS = frozenset(
    {
        "1", "2", "3", "4", "5", "6", "7", "9", "11", "13",
        "b3", "b5", "b6", "b7", "b9", "#5", "#9", "#11",
    }
)


def _pitch_class(note: str) -> int:
    match = _PITCH_RE.match(note.strip().replace("♯", "#").replace("♭", "b"))
    if match is None:
        raise ValueError(f"unrecognized note name: {note!r}")
    name = match.group(1)
    root = name[0].upper() + name[1:]
    return ROOT_PITCH[root]


def _quality_from_degrees(text: str) -> str:
    degrees = frozenset(
        token.strip().lower().replace("♯", "#").replace("♭", "b")
        for token in text.split(",")
        if token.strip()
    )
    if degrees in _MIREX_QUALITY:
        return _MIREX_QUALITY[degrees]
    if "b5" in degrees:
        return "dim"
    if "#5" in degrees:
        return "aug"
    if "2" in degrees:
        return "sus2"
    if "4" in degrees:
        return "sus4"
    if "b3" in degrees:
        return "m7" if "b7" in degrees else "m"
    if "7" in degrees:
        return "maj7"
    if "b7" in degrees:
        return "7"
    if "9" in degrees:
        return "add9"
    return ""


def _quality_from_suffix(suffix: str) -> str:
    """Fold a written quality suffix to the nearest supported quality."""
    text = re.sub(r"\s+", "", suffix)
    if not text:
        return ""
    lowered = text.lower()

    if "sus2" in lowered or lowered == "2":
        return "sus2"
    if "sus4" in lowered or lowered == "4":
        return "sus4"
    if lowered.startswith("dim") or lowered in {"o", "o7", "°"}:
        return "dim"
    if lowered.startswith("aug") or "+" in text:
        return "aug"
    # Checked before the minor family: lowercasing would turn "M7" into "m7".
    if lowered.startswith("maj") or text.startswith("M") or "Δ" in text:
        return "maj7" if any(n in lowered for n in ("7", "9", "11", "13")) else ""
    if lowered.startswith("add"):
        return "add9"
    if lowered.startswith(("m7", "min7", "minor7", "m9", "m11", "m13", "m6")):
        return "m7"
    if lowered in {"m", "min", "minor", "-"}:
        return "m"
    if lowered.startswith("7") or lowered in {"dom", "dom7", "9", "11", "13"}:
        return "7"
    if "7" in lowered:
        return "7"
    if lowered in {"6", "69"}:
        return "maj7"
    return "N"


def normalize_symbol(raw: str) -> str:
    """Return a supported display symbol, or ``"N"`` for silence/unknown input."""
    text = raw.strip().replace("♯", "#").replace("♭", "b")
    if not text or text.upper() in SILENCE_LABELS:
        return "N"

    match = _ROOT_RE.match(text)
    if match is None:
        return "N"
    root_raw = match.group(1)
    root = root_raw[0].upper() + root_raw[1:]
    if root not in ROOT_PITCH:
        return "N"

    rest = match.group(2).strip()
    if rest.startswith("/"):  # slash chord: bass note is out of scope for v1
        rest = ""
    else:
        rest = rest.split("/", 1)[0].strip()
    bare_minus = rest == "-"  # "C-" is a common shorthand for minor
    rest = rest.lstrip(": _").strip()
    if rest.startswith("-") and len(rest) > 1:  # "C-maj" style separator
        rest = rest[1:].strip()

    # Read the written suffix without its annotation so alterations like
    # "7(b9)" keep their explicit quality, then merge in degree-list labels.
    written_suffix = re.sub(r"\([^)]*\)", "", rest).strip()
    written = "m" if bare_minus else _quality_from_suffix(written_suffix)
    parenthesized = re.search(r"\(([^)]*)\)", rest)
    if parenthesized:
        degrees = frozenset(
            token.strip().lower().replace("♯", "#").replace("♭", "b")
            for token in parenthesized.group(1).split(",")
            if token.strip()
        )
        if "1" in degrees and degrees <= _DEGREE_TOKENS:
            # An unrecognized degree list (e.g. "(1,3,5)") must not erase the
            # written quality of labels such as "C7(1,3,5)".
            quality = _quality_from_degrees(parenthesized.group(1)) or written
        else:
            quality = written
    else:
        quality = written
    if quality == "N":
        return "N"
    return root + quality


def transpose(symbol: str, semitones: int) -> str:
    """Move a chord root by whole semitones, preserving its quality."""
    normalized = normalize_symbol(symbol)
    if normalized == "N":
        return "N"
    root = _ROOT_RE.match(normalized).group(1)
    quality = normalized[len(root) :]
    shifted = (ROOT_PITCH[root] + semitones) % 12
    return PITCH_NAMES[shifted] + quality


def chord_notes(symbol: str) -> tuple[str, ...]:
    """Return the chord tones of ``symbol`` in canonical sharp spelling."""
    normalized = normalize_symbol(symbol)
    if normalized == "N":
        return ()
    root = _ROOT_RE.match(normalized).group(1)
    quality = normalized[len(root) :]
    offset = ROOT_PITCH[root]
    return tuple(PITCH_NAMES[(offset + interval) % 12] for interval in INTERVALS[quality])


def note_at_fret(tuning: str, string_index: int, fret: int) -> str:
    """Return the canonical note name at ``fret`` on ``string_index`` of ``tuning``."""
    open_note = tuning.split(",")[string_index].strip()
    return PITCH_NAMES[(_pitch_class(open_note) + fret) % 12]


def voicing(symbol: str, tuning: str = DEFAULT_TUNING) -> tuple[int | None, ...]:
    """Return one fret per string (``None`` = muted), frets in 0..12.

    A dynamic program searches all assignments that cover every chord tone and
    keeps the one with the lowest maximum fret, then the fewest/lowest played
    low strings, then the smallest total fret count. Non-chord tones are never
    played; every chord tone is present at least once.
    """
    strings = [string.strip() for string in tuning.split(",")]
    count = len(strings)
    normalized = normalize_symbol(symbol)
    if normalized == "N":
        return (None,) * count

    target = frozenset(_pitch_class(note) for note in chord_notes(normalized))
    options: list[list[tuple[int, int | None]]] = []
    for string in strings:
        open_pitch = _pitch_class(string)
        choices: list[tuple[int, int | None]] = [(-1, None)]
        choices.extend(
            (fret, pitch)
            for fret in range(13)
            if (pitch := (open_pitch + fret) % 12) in target
        )
        options.append(choices)

    # state: covered pitch classes -> (sort key, assignment with -1 for muted)
    dp: dict[frozenset[int], tuple[tuple[int, int, int, tuple[int, ...]], tuple[int, ...]]] = {
        frozenset(): ((0, 0, 0, ()), ())
    }
    for index, choices in enumerate(options):
        upcoming: dict[
            frozenset[int], tuple[tuple[int, int, int, tuple[int, ...]], tuple[int, ...]]
        ] = {}
        for covered, (key, assignment) in dp.items():
            for fret, pitch in choices:
                next_covered = covered if fret == -1 else covered | {pitch}
                played = fret != -1
                next_key = (
                    max(key[0], fret if played else 0),
                    key[1] + (count - index if played and index < 2 else 0),
                    key[2] + (fret if played else 0),
                    key[3] + (fret,),
                )
                candidate = (next_key, assignment + (fret,))
                if next_covered not in upcoming or next_key < upcoming[next_covered][0]:
                    upcoming[next_covered] = candidate
        dp = upcoming

    _, assignment = dp[target]
    return tuple(None if fret == -1 else fret for fret in assignment)
