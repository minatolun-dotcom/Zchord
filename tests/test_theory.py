import pytest

from server.theory import (
    SUPPORTED_QUALITIES,
    chord_notes,
    normalize_symbol,
    note_at_fret,
    voicing,
)

DEFAULT_TUNING = "E2,A2,D3,G3,B3,E4"


def test_normalize_symbol_accepts_aliases():
    assert normalize_symbol("Cmaj") == "C"
    assert normalize_symbol("C:min") == "Cm"
    assert normalize_symbol("C-") == "Cm"
    assert normalize_symbol("N") == "N"


def test_normalize_symbol_folds_exotic_to_supported():
    assert normalize_symbol("C9") == "C7"


def test_chord_notes_major_and_minor():
    assert chord_notes("C") == ("C", "E", "G")
    assert chord_notes("Am") == ("A", "C", "E")


def test_voicing_is_six_frets_and_playable():
    v = voicing("C")
    assert len(v) == 6
    assert all(f is None or 0 <= f <= 12 for f in v)
    assert set(chord_notes("C")).issubset(
        {note_at_fret(DEFAULT_TUNING, i, f) for i, f in enumerate(v) if f is not None}
    )


def test_transpose_shifts_root_and_keeps_quality():
    from server.theory import transpose

    assert transpose("C", 2) == "D"
    assert transpose("Am", -1) == "G#m"
    assert transpose("F#7", 5) == "B7"
    assert transpose("N", 3) == "N"


def test_voicing_of_silence_is_all_muted():
    assert voicing("N") == (None,) * 6


def test_supported_qualities_are_exactly_the_brief_set():
    assert SUPPORTED_QUALITIES == (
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


@pytest.mark.parametrize(
    "quality, expected",
    [
        ("", ("C", "E", "G")),
        ("m", ("C", "D#", "G")),
        ("7", ("C", "E", "G", "A#")),
        ("maj7", ("C", "E", "G", "B")),
        ("m7", ("C", "D#", "G", "A#")),
        ("sus2", ("C", "D", "G")),
        ("sus4", ("C", "F", "G")),
        ("dim", ("C", "D#", "F#")),
        ("aug", ("C", "E", "G#")),
        ("add9", ("C", "E", "G", "D")),
    ],
)
def test_every_quality_uses_the_brief_interval_set(quality, expected):
    assert chord_notes("C" + quality) == expected


def test_enharmonic_roots_share_pitch_classes():
    assert chord_notes("Db") == chord_notes("C#")


def test_normalize_symbol_accepts_mirex_style_label():
    assert normalize_symbol("C:(1,3,5)") == "C"
    assert normalize_symbol("C:(1,3,5,9)") == "Cadd9"
    assert normalize_symbol("C:(1,3,5,b7,9)") == "C7"


def test_normalize_symbol_preserves_quality_with_annotated_alterations():
    assert normalize_symbol("C7(b9)") == "C7"
    assert normalize_symbol("Cmaj7(#11)") == "Cmaj7"
    assert normalize_symbol("C7(#9)") == "C7"
    assert normalize_symbol("Csus4(no3)") == "Csus4"
    assert normalize_symbol("C7(1,3,5)") == "C7"


def test_annotated_alteration_keeps_chord_tones_and_voicing():
    assert chord_notes("C7(b9)") == chord_notes("C7")
    v = voicing("C7(b9)")
    played = {
        note_at_fret(DEFAULT_TUNING, i, f) for i, f in enumerate(v) if f is not None
    }
    assert set(chord_notes("C7")).issubset(played)


def test_normalize_symbol_ignores_slash_bass():
    assert normalize_symbol("C/E") == "C"


def test_unrecognized_symbol_is_silence():
    assert normalize_symbol("not a chord") == "N"


def test_note_at_fret_walks_up_the_neck():
    assert note_at_fret(DEFAULT_TUNING, 0, 0) == "E"
    assert note_at_fret(DEFAULT_TUNING, 0, 12) == "E"
    assert note_at_fret(DEFAULT_TUNING, 4, 1) == "C"


@pytest.mark.parametrize(
    "root",
    ["C", "C#", "Db", "D", "Eb", "E", "F", "F#", "Gb", "G", "Ab", "A", "Bb", "B"],
)
@pytest.mark.parametrize("quality", SUPPORTED_QUALITIES)
def test_every_supported_chord_has_a_playable_voicing(root, quality):
    symbol = normalize_symbol(root + quality)
    v = voicing(symbol)
    assert len(v) == 6
    assert all(f is None or 0 <= f <= 12 for f in v)
    played = {
        note_at_fret(DEFAULT_TUNING, i, f)
        for i, f in enumerate(v)
        if f is not None
    }
    assert set(chord_notes(symbol)).issubset(played)
