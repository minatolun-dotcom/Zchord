"""Phase-0 engine seam: the factory defaults to legacy and the legacy engine
wraps the recognizer/align calls that jobs.py used to make directly."""

from pathlib import Path

from server.engine import EngineProtocol, LegacyEngine, get_engine
from server.recognizer import FramePrediction
from server.schemas import AnalysisResult


def test_get_engine_defaults_to_legacy(monkeypatch):
    monkeypatch.delenv("REA_CHORD_ENGINE", raising=False)
    assert get_engine().name == "legacy"


def test_get_engine_satisfies_protocol():
    assert isinstance(get_engine(), EngineProtocol)


def test_engine_factory_is_lazy(monkeypatch):
    """The default engine factory must not need torch (BTC is opt-in via the flag)."""
    import sys

    monkeypatch.setitem(sys.modules, "torch", None)
    assert get_engine().name == "legacy"


def test_get_engine_selects_nnls_v2_and_it_is_working(monkeypatch, tmp_path):
    """REA_CHORD_ENGINE=nnls_v2 (read once at import) selects a usable v2 engine.

    The default stays legacy; this exercises the explicit opt-in path through
    the production factory, not the benchmark-local comparison adapter.
    """
    import numpy as np

    import server.benchmark_v2 as benchmark_v2
    import server.engine as engine
    from server.features import FeatureSet

    monkeypatch.setattr(engine, "_ENGINE_NAME", "nnls_v2")
    selected = engine.get_engine()

    assert selected.name == "nnls_v2"
    assert isinstance(selected, engine.EngineProtocol)
    assert engine._ENGINE_FACTORIES["legacy"] is engine.LegacyEngine
    assert engine._ENGINE_FACTORIES["nnls_v2"] is engine._nnls_v2_factory

    # Stub only the heavy feature extraction/beat stages to prove the selected
    # engine runs the real v2 stages end to end and returns a valid result.
    wav = tmp_path / "tone.wav"
    wav.write_bytes(b"WAV")
    chroma = np.tile(np.eye(12)[0], (20, 1)).T
    monkeypatch.setattr(
        benchmark_v2,
        "compute_features",
        lambda _path, _config: FeatureSet(
            chroma=chroma,
            bass_chroma=chroma.copy(),
            times=np.arange(20) * 0.1,
            tuning_cents=0.0,
            harmonic_change=np.zeros(20),
        ),
    )
    monkeypatch.setattr(benchmark_v2.align, "beat_grid", lambda _path: [0.0, 0.5, 1.0])

    result = selected.analyze(wav)

    assert result.engine == "nnls_v2"
    assert result.segments
    assert result.key is not None
    assert result.match_strength is not None


def test_legacy_engine_wraps_recognizer_and_align(monkeypatch, tmp_path):
    """The legacy engine must call the same functions jobs.py used to call."""
    wav = tmp_path / "audio.wav"
    wav.write_bytes(b"WAV")
    calls: list[tuple[str, Path]] = []

    def fake_predict(path: Path):
        calls.append(("predict_chords", path))
        return [FramePrediction(time=0.0, symbol="C", confidence=0.9)]

    def fake_beats(path: Path):
        calls.append(("beat_grid", path))
        return [0.0, 0.5, 1.0, 1.5]

    monkeypatch.setattr("server.recognizer.predict_chords", fake_predict)
    monkeypatch.setattr("server.align.beat_grid", fake_beats)

    result = LegacyEngine().analyze(wav)

    assert isinstance(result, AnalysisResult)
    assert result.engine == "legacy"
    assert result.bpm == 120.0
    assert [segment.chord for segment in result.segments] == ["C"]
    assert calls == [("predict_chords", wav), ("beat_grid", wav)]


def test_stored_engine_identity_survives_round_trip_and_correction(monkeypatch):
    """Stored analyses keep their engine; a correction is not a re-analysis."""
    import server.jobs as jobs

    stored = AnalysisResult(
        segments=[],
        instrument="guitar",
        model="baseline",
        engine="legacy",
    )
    assert AnalysisResult.model_validate_json(stored.model_dump_json()).engine == "legacy"

    monkeypatch.setattr(jobs, "get_analysis", lambda _song_id: stored)
    written: list[AnalysisResult] = []
    monkeypatch.setattr(jobs, "_write", lambda _path, model: written.append(model))

    jobs.save_correction("a" * 32, [])
    assert written[0].engine == "legacy"
