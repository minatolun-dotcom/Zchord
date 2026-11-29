"""The analysis cache follows audio, engine id/version and config version, never mode."""

import pytest

import server.cache as cache
from server.schemas import AnalysisResult, ChordSegment
from server.tuning import TuningConfig


@pytest.fixture
def cache_dir(tmp_path, monkeypatch):
    target = tmp_path / "cache"
    monkeypatch.setattr(cache, "CACHE_DIR", target)
    return target


def test_cache_key_changes_with_engine(tmp_path):
    wav = tmp_path / "a.wav"
    wav.write_bytes(b"x")
    assert cache.cache_key(wav, "legacy", "1", TuningConfig()) != cache.cache_key(
        wav, "nnls_v2", "1", TuningConfig()
    )


def test_cache_key_separates_engine_id_at_same_version(tmp_path):
    wav = tmp_path / "a.wav"
    wav.write_bytes(b"x")
    assert cache.cache_key(wav, "legacy", "1", TuningConfig()) != cache.cache_key(
        wav, "nnls_v2", "1", TuningConfig()
    )


def test_cache_key_separates_engine_version_at_same_id(tmp_path):
    wav = tmp_path / "a.wav"
    wav.write_bytes(b"x")
    assert cache.cache_key(wav, "legacy", "1", TuningConfig()) != cache.cache_key(
        wav, "legacy", "2", TuningConfig()
    )


def test_cache_key_tracks_audio_and_config_version_but_not_display_mode(tmp_path):
    wav = tmp_path / "a.wav"
    wav.write_bytes(b"x")
    advanced = TuningConfig(vocabulary_mode="advanced")
    baseline = cache.cache_key(wav, "legacy", "1", advanced)

    assert baseline == cache.cache_key(wav, "legacy", "1", TuningConfig())

    other_audio = tmp_path / "b.wav"
    other_audio.write_bytes(b"y")
    assert baseline != cache.cache_key(other_audio, "legacy", "1", advanced)
    assert baseline != cache.cache_key(wav, "legacy", "1", TuningConfig(version=3))

    # Display mode is a view-time mapping: it cannot invalidate an analysis.
    beginner = TuningConfig(vocabulary_mode="beginner")
    assert cache.cache_key(wav, "legacy", "1", beginner) == cache.cache_key(
        wav, "legacy", "1", advanced
    )


def test_read_cached_miss_returns_none(cache_dir):
    assert cache.read_cached("f" * 64) is None
    assert cache.read_cached("no-such-entry") is None


def test_write_and_read_cached_round_trip(cache_dir):
    from server.key import KeyRegion

    result = AnalysisResult(
        segments=[
            ChordSegment(start=0.0, end=2.0, chord="C7/E", confidence=0.6, bass="E")
        ],
        instrument="guitar",
        model="nnls_v2",
        engine="nnls_v2",
        engine_version="2",
        key="C",
        key_regions=[KeyRegion(0.0, 2.0, "C", 0.4)],
        match_strength=[0.6],
    )
    wav = cache_dir.parent / "audio.wav"
    wav.write_bytes(b"RIFF")
    key = cache.cache_key(wav, "nnls_v2", "2", TuningConfig())

    cache.write_cached(key, result)

    assert cache.read_cached(key) == result
    assert (cache_dir / f"{key}.json").is_file()
    assert list(cache_dir.glob("*.tmp")) == []
    assert list(cache_dir.glob(".*.tmp")) == []


def test_read_cached_treats_corrupt_entry_as_miss(cache_dir):
    key = "a" * 64
    (cache_dir / f"{key}.json").parent.mkdir(parents=True, exist_ok=True)
    (cache_dir / f"{key}.json").write_text("{not json", encoding="utf-8")

    assert cache.read_cached(key) is None


def test_cache_rejects_keys_that_escape_the_cache_dir(cache_dir):
    with pytest.raises(ValueError):
        cache.read_cached("../escape")
    with pytest.raises(ValueError):
        cache.write_cached("../escape", AnalysisResult(segments=[], instrument="guitar", model="x"))
