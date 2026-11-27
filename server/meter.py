"""Meter (time signature) inference from the beat grid and chord changes.

The meter is inferred by scoring candidate beat counts per bar (2, 3, 4 and 6)
against how often chord changes land on candidate downbeats.  The winner is the
candidate with the highest explained-change score; the score is a hit rate over
the observed changes and doubles as the bounded confidence, so a meter is only
reported when it clears :data:`CONFIDENCE_THRESHOLD`.  Nothing is ever invented:
below the threshold the result is ``None`` and the UI shows no bar markers.
"""

from __future__ import annotations

from statistics import median

from server.schemas import ChordSegment, MeterInfo

# Candidate beat counts per bar, from the design doc's meter vocabulary
# (2/4, 3/4, 4/4, 6/8).
CANDIDATE_BEATS_PER_BAR: tuple[int, ...] = (2, 3, 4, 6)

_SIGNATURE_BY_BEATS: dict[int, str] = {2: "2/4", 3: "3/4", 4: "4/4", 6: "6/8"}

CONFIDENCE_THRESHOLD: float = 0.35

# Epsilon for float comparison of beat positions; never a fuzzy guess.
_EPSILON_S: float = 1e-6


def _beat_seconds(beats: list[float]) -> float | None:
    """Return the median inter-beat interval in seconds."""
    intervals = [
        later - earlier
        for earlier, later in zip(beats, beats[1:])
        if later > earlier
    ]
    if not intervals:
        return None
    return float(median(intervals))


def _chord_changes(segments: list[ChordSegment]) -> list[float]:
    """Return change times (segment starts) where the chord symbol moves."""
    changes: list[float] = []
    previous: str | None = None
    for segment in sorted(segments, key=lambda segment: segment.start):
        if previous is None or segment.chord != previous:
            changes.append(float(segment.start))
        previous = segment.chord
    return changes


def _on_downbeat(change: float, bar_seconds: float) -> bool:
    """Whether a change lands on a candidate downbeat of the bar grid.

    A landing is a downbeat only when it sits on a whole bar boundary; a
    half-bar landing (for example beat 2 of a 4/4 bar) is a real beat but never
    a downbeat, so it scores no hit.
    """
    position = change / bar_seconds if bar_seconds > 0.0 else 0.0
    index = round(position)
    return index >= 0 and abs(position - index) * bar_seconds <= _EPSILON_S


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

    changes = _chord_changes(segments)
    if len(changes) < 2:
        # One chord, or only the opening position: no change evidence.
        return None

    best_score = -1.0
    best_beats_per_bar = 0
    best_bar_seconds = 0.0
    # Candidates are visited strongest-first; ties keep the larger beat count,
    # so an ambiguous 2/4-vs-4/4 grid resolves to the wider, more common bar.
    for beats_per_bar in sorted(CANDIDATE_BEATS_PER_BAR, reverse=True):
        bar_seconds = beats_per_bar * beat_seconds
        hits = sum(1 for change in changes if _on_downbeat(change, bar_seconds))
        score = hits / len(changes)
        if score > best_score:
            best_score = score
            best_beats_per_bar = beats_per_bar
            best_bar_seconds = bar_seconds

    if best_score < confidence_threshold:
        return None

    last_end = max((segment.end for segment in segments), default=0.0)
    bar_times: list[float] = []
    start = 0.0
    while start <= last_end + _EPSILON_S:
        bar_times.append(start)
        start += best_bar_seconds

    return MeterInfo(
        signature=_SIGNATURE_BY_BEATS[best_beats_per_bar],
        confidence=best_score,
        bar_times=bar_times,
    )
