"""Hybrid engine: BTC chord identities on NNLS-v2 boundaries."""

from pathlib import Path

import pytest

from server import hybrid_engine
from server.schemas import AnalysisResult, ChordSegment


def seg(start: float, end: float, chord: str, confidence: float = 0.9) -> ChordSegment:
    return ChordSegment(start=start, end=end, chord=chord, confidence=confidence)


class StubEngine:
    def __init__(self, result: AnalysisResult):
        self.result = result

    def analyze(self, _path: Path) -> AnalysisResult:
        return self.result


def result(segments: list[ChordSegment], **overrides) -> AnalysisResult:
    values = dict(
        segments=segments,
        instrument="guitar",
        model="baseline",
        bpm=120.0,
        engine="stub",
    )
    values.update(overrides)
    return AnalysisResult(**values)


@pytest.fixture
def both_engines(monkeypatch):
    def install(btc: AnalysisResult, v2: AnalysisResult):
        monkeypatch.setattr(hybrid_engine, "BTCEngine", lambda: StubEngine(btc))
        monkeypatch.setattr(hybrid_engine, "NNLSV2Engine", lambda: StubEngine(v2))

    return install


def test_hybrid_uses_nnls_boundaries_and_btc_labels(both_engines):
    btc = result([seg(0, 1, "C"), seg(1, 2, "G"), seg(2, 3, "C")])
    v2 = result([seg(0, 1.5, "C"), seg(1.5, 3, "Am")])
    both_engines(btc, v2)

    out = hybrid_engine.HybridEngine().analyze(Path("tone.wav"))

    assert [(s.start, s.end, s.chord) for s in out.segments] == [(0.0, 3.0, "C")]
    assert out.engine == "hybrid"
    assert out.engine_version == "hybrid-1"


def test_hybrid_keeps_a_real_change_at_an_nnls_boundary(both_engines):
    btc = result([seg(0, 1, "C"), seg(1, 3, "G")])
    v2 = result([seg(0, 1.5, "C"), seg(1.5, 3, "G")])
    both_engines(btc, v2)

    out = hybrid_engine.HybridEngine().analyze(Path("tone.wav"))

    assert [(s.start, s.end, s.chord) for s in out.segments] == [
        (0.0, 1.5, "C"),
        (1.5, 3.0, "G"),
    ]


def test_hybrid_merges_a_short_uncertain_run(both_engines):
    btc = result(
        [seg(0, 1, "C", 0.95), seg(1, 1.2, "G", 0.2), seg(1.2, 3, "C", 0.95)]
    )
    v2 = result([seg(0, 1, "C"), seg(1, 1.2, "G"), seg(1.2, 3, "C")])
    both_engines(btc, v2)

    out = hybrid_engine.HybridEngine().analyze(Path("tone.wav"))

    assert [(s.start, s.chord) for s in out.segments] == [(0.0, "C")]


def test_hybrid_preserves_nnls_evidence(both_engines):
    from server.key import KeyRegion
    from server.schemas import MeterInfo

    key = [KeyRegion(start=0.0, end=3.0, key="C", confidence=0.8)]
    meter = MeterInfo(signature="4/4", confidence=0.8, bar_times=[0.0, 2.0])
    v2 = result(
        [seg(0, 3, "C")],
        key="C",
        key_regions=key,
        match_strength=[0.7],
        meter=meter,
    )
    both_engines(result([seg(0, 3, "C")]), v2)

    out = hybrid_engine.HybridEngine().analyze(Path("tone.wav"))

    assert out.key == "C"
    assert out.key_regions == key
    assert out.bpm == 120.0
    assert out.meter == meter
    assert out.match_strength == [pytest.approx(0.9)]


def test_hybrid_handles_empty_results(both_engines):
    both_engines(result([]), result([]))
    out = hybrid_engine.HybridEngine().analyze(Path("tone.wav"))
    assert out.segments == []
    assert out.bpm == 120.0
