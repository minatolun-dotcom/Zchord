import types
from pathlib import Path

from scripts.profile_analysis import time_engine_callable


def test_time_engine_reports_seconds_and_segments(tmp_path: Path):
    wav = tmp_path / "a.wav"
    wav.write_bytes(b"RIFF")
    stub = types.SimpleNamespace(
        name="stub",
        analyze=lambda _path: types.SimpleNamespace(segments=[1, 2]),
    )
    result = time_engine_callable(stub, wav)
    assert result["engine"] == "stub"
    assert result["segments"] == 2
    assert result["seconds"] >= 0
