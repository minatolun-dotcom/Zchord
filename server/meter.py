"""Meter (time signature) inference from the beat grid and chord changes.

The meter is inferred by scoring candidate beat counts per bar (2, 3, 4 and 6)
against how often chord changes land on candidate downbeats.  Whole-bar
landings get full credit; a 4/4 half-bar landing gets the design's discounted
credit, and a 2-beat bar is itself discounted because it is only half of a
four-beat measure.  The winning score doubles as the bounded confidence, so a
meter is only reported when it clears :data:`CONFIDENCE_THRESHOLD`.  Nothing is
ever invented: below the threshold the result is ``None`` and the UI shows no
bar markers.  Bar starts are taken from the detected beat times, never from an
idealised grid anchored at zero.
"""

from __future__ import annotations

from statistics import median

from server.schemas import ChordSegment, MeterInfo

# Candidate beat counts per bar, from the design doc's meter vocabulary
# (2/4, 3/4, 4/4, 6/8).
CANDIDATE_BEATS_PER_BAR: tuple[int, ...] = (2, 3, 4, 6)

_SIGNATURE_BY_BEATS: dict[int, str] = {2: "2/4", 3: "3/4", 4: "4/4", 6: "6/8"}

CONFIDENCE_THRESHOLD: float = 0.35

# A landing may sit a quarter of a beat away from the ideal grid position:
# generous enough for snapped chord starts, never enough to reach the next beat.
_LANDING_TOLERANCE_BEATS: float = 0.25

# The planned half-bar discount: a change on beat 3 of a 4/4 bar is real
# evidence, but weaker than a downbeat.
_HALF_BAR_CREDIT: float = 0.5

# A 2-beat bar is half of the reference 4-beat measure, so its whole-bar hits
# carry the same discounted weight. This resolves the ambiguous 2/4-vs-4/4
# grid in favour of 4/4 when changes land on beats 1 and 3.
_BAR_WEIGHT: dict[int, float] = {2: 0.5, 3: 1.0, 4: 1.0, 6: 1.0}


def _chord_changes(segments: list[ChordSegment]) -> list[float]:
    """Return change times (segment starts) where the chord symbol moves."""
    changes: list[float] = []
    previous: str | None = None
    for segment in sorted(segments, key=lambda segment: segment.start):
        if previous is None or segment.chord != previous:
            changes.append(float(segment.start))
        previous = segment.chord
    return changes


def _landing_credit(
    change: float,
    origin: float,
    bar_seconds: float,
    beats_per_bar: int,
    tolerance_s: float,
) -> float:
    """Credit a chord change for landing on a candidate bar or half-bar.

    Positions are measured from ``origin`` (the first detected beat), so an
    audio file that does not begin on a downbeat still scores on its real grid.
    """
    if bar_seconds <= 0.0:
        return 0.0
    position = (change - origin) / bar_seconds
    nearest_bar = round(position)
    if nearest_bar >= 0 and abs(position - nearest_bar) * bar_seconds <= tolerance_s:
        return 1.0
    if beats_per_bar == 4:
        half_index = round(position * 2)
        if half_index >= 0 and half_index % 2 == 1:
            half_position = half_index / 2
            if abs(position - half_position) * bar_seconds <= tolerance_s:
                return _HALF_BAR_CREDIT
    return 0.0


def estimate_meter(
    beats: list[float],
    segments: list[ChordSegment],
    confidence_threshold: float = CONFIDENCE_THRESHOLD,
) -> MeterInfo | None:
    """Infer the time signature and bar starts from beats and chord changes.

    Returns ``None`` when there is no chord-change evidence or when the best
    candidate score stays below ``confidence_threshold``; the analysis then
    keeps ``meter`` unset instead of reporting a guess.
    """
    if len(segments) < 2:
        # Without at least one real change there is no meter evidence at all.
        return None
    intervals = [
        later - earlier
        for earlier, later in zip(beats, beats[1:])
        if later > earlier
    ]
    if not intervals:
        return None
    beat_seconds = float(median(intervals))
    tolerance_s = max(1e-6, beat_seconds * _LANDING_TOLERANCE_BEATS)

    changes = _chord_changes(segments)
    if len(changes) < 2:
        # One chord, or only the opening position: no change evidence.
        return None

    origin = float(beats[0])
    best_score = -1.0
    best_credit = 0.0
    best_beats_per_bar = 0
    best_bar_seconds = 0.0
    # Widest-bar-first iteration makes exact ties keep the larger beat count;
    # an ambiguous 2/4-vs-4/4 grid resolves to the wider, more common bar.
    for beats_per_bar in sorted(CANDIDATE_BEATS_PER_BAR, reverse=True):
        bar_seconds = beats_per_bar * beat_seconds
        credit = sum(
            _landing_credit(change, origin, bar_seconds, beats_per_bar, tolerance_s)
            for change in changes
        )
        score = (credit / len(changes)) * _BAR_WEIGHT[beats_per_bar]
        if score > best_score:
            best_score = score
            best_credit = credit
            best_beats_per_bar = beats_per_bar
            best_bar_seconds = bar_seconds

    if best_score < confidence_threshold:
        return None

    # Confidence stays a bounded hit rate, including half-bar credit, while
    # candidate ranking uses the discounted bar weight defined above.
    confidence = min(1.0, best_credit / len(changes))
    last_end = max((segment.end for segment in segments), default=0.0)
    # Store actual detected beat times, not a grid rebuilt from rounded BPM:
    # the UI matches its rounded-BPM beat cells to these with a beat-fraction
    # tolerance, so tints survive tempo drift over a long song.
    bar_times = [float(beats[index]) for index in range(0, len(beats), best_beats_per_bar)]
    last_bar = bar_times[-1]
    while last_bar + best_bar_seconds <= last_end + tolerance_s:
        last_bar += best_bar_seconds
        bar_times.append(last_bar)

    return MeterInfo(
        signature=_SIGNATURE_BY_BEATS[best_beats_per_bar],
        confidence=confidence,
        bar_times=bar_times,
    )
