from pathlib import Path

import pytest

from server.learned_engine import LearnedEngine


def test_missing_checkpoint_raises_clearly(monkeypatch, tmp_path: Path):
    monkeypatch.setattr(
        "server.learned_engine._checkpoint_path", lambda: tmp_path / "absent.pt"
    )
    with pytest.raises(FileNotFoundError, match="learned checkpoint"):
        LearnedEngine().analyze(tmp_path / "song.wav")


def test_factory_selects_learned_only_when_requested(monkeypatch):
    import server.benchmark_v2 as benchmark_v2
    import server.engine as engine

    monkeypatch.setattr(engine, "_ENGINE_NAME", "learned")
    selected = engine.get_engine()
    assert selected.name == "learned"
    assert benchmark_v2.NNLSV2Engine.name == "nnls_v2"
