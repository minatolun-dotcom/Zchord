"""Old-vs-new benchmark runner: honest tables, blocked reports, pinned download."""

import hashlib
import json
import math
import re
import struct
import wave
from pathlib import Path

import pytest

import server.engine as engine_module
from server import benchmark_v2
from server.benchmark_v2 import (
    GUITARSET_RECORD_URL,
    GUITARSET_SHA256,
    GuitarSetUnavailable,
    ensure_guitarset,
    run_comparison,
)
from server.schemas import AnalysisResult, ChordSegment


def _write_wav(path: Path, seconds: float = 0.4) -> None:
    """A tiny mono 22,050 Hz WAV: enough for an ingestible fixture."""
    rate = 22050
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(rate)
        samples = b"".join(
            struct.pack("<h", int(6000 * math.sin(2 * math.pi * 220 * t / rate)))
            for t in range(int(rate * seconds))
        )
        handle.writeframes(samples)


def _write_jams(path: Path, annotators: int = 2) -> None:
    """A GuitarSet-shaped JAMS with one chord annotation per annotator."""
    document = {
        "file_metadata": {"title": path.stem, "license": "CC BY 4.0"},
        "annotations": [
            {
                "namespace": "chord_harte",
                "annotation_metadata": {"annotator": {"id": f"A{i}"}},
                "data": [
                    {"time": 0.0, "duration": 1.0, "value": "C:maj"},
                    {"time": 1.0, "duration": 1.0, "value": "G:maj"},
                ],
            }
            for i in range(1, annotators + 1)
        ],
    }
    path.write_text(json.dumps(document), encoding="utf-8")


@pytest.fixture
def paired_dirs(tmp_path: Path) -> tuple[Path, Path]:
    audio_dir = tmp_path / "audio"
    annotation_dir = tmp_path / "annotations"
    audio_dir.mkdir()
    annotation_dir.mkdir()
    for name in ("track1", "track2"):
        _write_wav(audio_dir / f"{name}.wav")
        _write_jams(annotation_dir / f"{name}.jams")
    return audio_dir, annotation_dir


def _write_mixed_bass_jams(path: Path) -> None:
    """Two annotators: one supplies a slash bass, the other does not."""
    document = {
        "annotations": [
            {
                "namespace": "chord_harte",
                "annotation_metadata": {"annotator": {"id": "A1"}},
                "data": [{"time": 0.0, "duration": 1.0, "value": "C:maj/E"}],
            },
            {
                "namespace": "chord_harte",
                "annotation_metadata": {"annotator": {"id": "A2"}},
                "data": [{"time": 0.0, "duration": 1.0, "value": "C:maj"}],
            },
        ]
    }
    path.write_text(json.dumps(document), encoding="utf-8")


class _StubEngine:
    """Deterministic engine stand-in: the runner is under test, not decoding."""

    def __init__(self, name: str, second_chord: str) -> None:
        self.name = name
        self.second_chord = second_chord

    def analyze(self, wav_path: Path) -> AnalysisResult:
        return AnalysisResult(
            segments=[
                ChordSegment(start=0.0, end=1.0, chord="C", confidence=1.0),
                ChordSegment(
                    start=1.0, end=2.0, chord=self.second_chord, confidence=1.0
                ),
            ],
            instrument="guitar",
            model="baseline",
            engine=self.name,
        )


@pytest.fixture
def stub_engines(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    # ``comparison_factories()`` names the concrete engines on purpose (it never
    # calls ``get_engine()``), so patch those names, not the selector.
    monkeypatch.setattr(engine_module, "LegacyEngine", lambda: _StubEngine("legacy", "G"))
    monkeypatch.setattr(benchmark_v2, "NNLSV2Engine", lambda: _StubEngine("nnls_v2", "D"))
    # A per-test cache dir: the fixture WAV bytes are identical across runs, so a
    # shared cache would reuse another run's analysis instead of the stubs'.
    monkeypatch.setattr(benchmark_v2.cache, "CACHE_DIR", tmp_path / "engine-cache")


# --- pinned brief test ------------------------------------------------------


def test_run_comparison_reports_legacy_and_v2(
    paired_dirs: tuple[Path, Path], tmp_path: Path, stub_engines: None
):
    audio_dir, annotation_dir = paired_dirs
    result = run_comparison(
        audio_dir, annotation_dir, tmp_path, ["beginner", "intermediate"]
    )

    assert "legacy" in result and "nnls_v2" in result
    assert "raw_vocabulary_accuracy" in result["nnls_v2"]


# --- comparison shape, folding and honest gaps -----------------------------


def test_run_comparison_reports_beat_tracking_for_both_methods(
    paired_dirs: tuple[Path, Path], tmp_path: Path, stub_engines: None
):
    audio_dir, annotation_dir = paired_dirs
    for path in annotation_dir.glob("*.jams"):
        document = json.loads(path.read_text(encoding="utf-8"))
        document["annotations"].append(
            {
                "namespace": "beat_position",
                "data": [
                    {"time": float(i) * 0.5, "value": {"position": (i % 4) + 1}}
                    for i in range(4)
                ],
            }
        )
        path.write_text(json.dumps(document), encoding="utf-8")

    result = run_comparison(audio_dir, annotation_dir, tmp_path, ["intermediate"])
    beats = result["beats"]
    assert beats["track"]["tracks"] == 2
    assert beats["plp"]["tracks"] == 2
    assert 0.0 <= beats["track"]["median"] <= 1.0
    assert 0.0 <= beats["plp"]["median"] <= 1.0


def test_comparison_scores_every_annotator_and_mode(
    paired_dirs: tuple[Path, Path], tmp_path: Path, stub_engines: None
):
    audio_dir, annotation_dir = paired_dirs
    result = run_comparison(
        audio_dir,
        annotation_dir,
        tmp_path,
        ["beginner", "intermediate", "advanced"],
    )

    for name in ("legacy", "nnls_v2"):
        entry = result[name]
        assert entry["status"] == "ok"
        assert entry["tracks"] == 2
        assert set(entry["modes"]) == {"beginner", "intermediate", "advanced"}
        intermediate = entry["modes"]["intermediate"]["metrics"]
        # Every annotator of every track stays visible; no collapsed truth.
        assert len(intermediate["per_annotator"]) == 4
        assert intermediate["spread"]["root_accuracy"]["median"] == (
            1.0 if name == "legacy" else 0.5
        )
        assert intermediate["spread"]["root_accuracy"]["min"] == intermediate["spread"]["root_accuracy"]["median"]
        assert all(annotator_id.endswith(("/A1", "/A2")) for annotator_id in intermediate["annotator_ids"])
        # The raw rich-vocabulary number is published beside the folded table.
        assert intermediate["raw_vocabulary_accuracy"] is not None
        assert set(entry["errors"]) >= {"wrong_root", "false_transition"}

    # The legacy stand-in agrees with the annotations; the v2 stand-in does not.
    # Both numbers come from the same two tracks and both are published raw.
    assert result["legacy"]["modes"]["intermediate"]["metrics"]["raw_vocabulary_accuracy"] == 1.0
    assert result["legacy"]["raw_vocabulary_accuracy"] == 1.0
    assert result["nnls_v2"]["modes"]["intermediate"]["metrics"]["raw_vocabulary_accuracy"] == 0.5
    assert result["nnls_v2"]["raw_vocabulary_accuracy"] == 0.5


def test_missing_ground_truth_is_blocked_not_zero(
    paired_dirs: tuple[Path, Path], tmp_path: Path, stub_engines: None
):
    audio_dir, annotation_dir = paired_dirs
    result = run_comparison(audio_dir, annotation_dir, tmp_path, ["advanced"])

    for name in ("legacy", "nnls_v2"):
        metrics = result[name]["modes"]["advanced"]["metrics"]
        assert "inversion_accuracy" in metrics["blocked"]
        assert metrics["inversion_accuracy"] is None
        assert "no bass or slash annotation" in metrics["blocked_reasons"]["inversion_accuracy"]


def test_report_keeps_per_annotator_values_when_headline_blocked(
    tmp_path: Path, stub_engines: None
):
    audio_dir = tmp_path / "audio"
    annotation_dir = tmp_path / "annotations"
    audio_dir.mkdir()
    annotation_dir.mkdir()
    _write_wav(audio_dir / "track.wav")
    _write_mixed_bass_jams(annotation_dir / "track.jams")

    result = run_comparison(audio_dir, annotation_dir, tmp_path, ["advanced"])
    metrics = result["legacy"]["modes"]["advanced"]["metrics"]

    # One annotator has bass ground truth, the other does not: the headline
    # stays blocked, but the valid annotator's value is not discarded.
    assert metrics["inversion_accuracy"] is None
    assert "inversion_accuracy" in metrics["blocked"]
    assert sum("inversion_accuracy" in row for row in metrics["per_annotator"]) == 1

    report = (tmp_path / "accuracy-v2.md").read_text(encoding="utf-8")
    row = next(line for line in report.splitlines() if line.startswith("| inversion_accuracy |"))
    assert "BLOCKED" in row
    assert re.search(r"\d+\.\d{4}", row), row


def test_guitarset_mic_suffix_pairs_with_jams_stem(tmp_path: Path, stub_engines: None):
    audio_dir = tmp_path / "audio"
    annotation_dir = tmp_path / "annotations"
    audio_dir.mkdir()
    annotation_dir.mkdir()
    _write_wav(audio_dir / "01_Rock1-90-C_comp_mic.wav")
    _write_jams(annotation_dir / "01_Rock1-90-C_comp.jams")

    result = run_comparison(audio_dir, annotation_dir, tmp_path, ["intermediate"])

    assert result["legacy"]["status"] == "ok"
    assert result["legacy"]["tracks"] == 1
    assert result["legacy"]["modes"]["intermediate"]["metrics"]["annotator_ids"] == [
        "01_Rock1-90-C_comp/A1",
        "01_Rock1-90-C_comp/A2",
    ]


def test_empty_inputs_are_blocked_and_write_a_report(tmp_path: Path, stub_engines: None):
    audio_dir = tmp_path / "empty-audio"
    annotation_dir = tmp_path / "empty-annotations"
    audio_dir.mkdir()
    annotation_dir.mkdir()

    result = run_comparison(audio_dir, annotation_dir, tmp_path, ["beginner"])

    assert result["legacy"]["status"] == "blocked"
    assert result["legacy"]["tracks"] == 0
    assert result["legacy"]["raw_vocabulary_accuracy"] is None
    assert result["nnls_v2"]["status"] == "blocked"
    report = (tmp_path / "accuracy-v2.md").read_text(encoding="utf-8")
    assert "BLOCKED" in report
    assert "folding" in report.lower()


def test_report_shows_per_mode_per_annotator_tables(
    paired_dirs: tuple[Path, Path], tmp_path: Path, stub_engines: None
):
    audio_dir, annotation_dir = paired_dirs
    run_comparison(audio_dir, annotation_dir, tmp_path, ["beginner", "intermediate"])

    report = (tmp_path / "accuracy-v2.md").read_text(encoding="utf-8")
    assert "A1" in report and "A2" in report
    assert "raw rich-vocabulary" in report
    assert "intermediate" in report and "beginner" in report
    assert "inversion_accuracy" in report and "BLOCKED" in report


# --- GuitarSet download contract -------------------------------------------


def test_download_contract_is_pinned():
    assert GUITARSET_RECORD_URL == "https://zenodo.org/records/3371780"
    assert len(GUITARSET_SHA256["annotation.zip"]) == 64
    assert len(GUITARSET_SHA256["audio_mono-mic.zip"]) == 64
    assert all(
        all(character in "0123456789abcdef" for character in digest)
        for digest in GUITARSET_SHA256.values()
    )


def test_guitarset_global_key_is_ground_truth_not_inferred(tmp_path: Path):
    from server.benchmark_v2 import _guitarset_global_key, _with_global_key
    from server.importer import import_annotations
    from server.metrics_v2 import annotated_key

    path = tmp_path / "with-key.jams"
    document = {
        "annotations": [
            {
                "namespace": "chord",
                "data": [{"time": 0.0, "duration": 1.0, "value": "D:min"}],
            },
            {
                "namespace": "key_mode",
                "data": [{"time": 0.0, "duration": 1.0, "value": "D:minor"}],
            },
        ]
    }
    path.write_text(json.dumps(document), encoding="utf-8")

    assert _guitarset_global_key(path) == "D:minor"
    records = _with_global_key(import_annotations(path), path)
    assert annotated_key(records[0]) == "Dm"
    assert records[0].original_label == "D:min"  # original annotation untouched


def test_ensure_guitarset_rejects_checksum_mismatch(monkeypatch, tmp_path: Path):
    root = tmp_path / "guitarset"
    monkeypatch.setattr(benchmark_v2, "GUITARSET_ROOT", root)
    monkeypatch.setitem(benchmark_v2.GUITARSET_SHA256, "annotation.zip", "0" * 64)

    def fake_fetch(url: str, destination: Path) -> None:
        destination.write_bytes(b"not the Zenodo archive")

    monkeypatch.setattr(benchmark_v2, "_fetch", fake_fetch)
    with pytest.raises(GuitarSetUnavailable, match="SHA-256") as error:
        ensure_guitarset()

    # A bad pin must never silently discard a 39 MB / 626 MB download.
    archive = root / "annotation.zip"
    assert archive.is_file() and archive.read_bytes() == b"not the Zenodo archive"
    assert "sha256sum" in str(error.value)
    assert str(archive) in str(error.value)


def test_audio_sha256_env_override_is_scoped_and_validated(monkeypatch):
    from server.benchmark_v2 import _expected_sha256

    pinned = benchmark_v2.GUITARSET_SHA256["audio_mono-mic.zip"]
    monkeypatch.delenv("REA_GUITARSET_AUDIO_SHA256", raising=False)
    assert _expected_sha256("audio_mono-mic.zip") == pinned

    digest = "a" * 64
    monkeypatch.setenv("REA_GUITARSET_AUDIO_SHA256", digest)
    assert _expected_sha256("audio_mono-mic.zip") == digest
    # The annotation pin was computed locally; the override must not touch it.
    assert _expected_sha256("annotation.zip") == benchmark_v2.GUITARSET_SHA256["annotation.zip"]

    monkeypatch.setenv("REA_GUITARSET_AUDIO_SHA256", "not-a-digest")
    with pytest.raises(GuitarSetUnavailable, match="64-character"):
        _expected_sha256("audio_mono-mic.zip")


def test_verified_audio_digest_override_passes_checksum(monkeypatch, tmp_path: Path):
    from server.benchmark_v2 import _expected_sha256, _verify

    archive = tmp_path / "audio_mono-mic.zip"
    archive.write_bytes(b"locally verified Zenodo bytes")
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    monkeypatch.setenv("REA_GUITARSET_AUDIO_SHA256", digest)

    _verify(archive, _expected_sha256("audio_mono-mic.zip"))
    assert archive.is_file()


def test_ensure_guitarset_returns_existing_installation(monkeypatch, tmp_path: Path):
    root = tmp_path / "guitarset"
    (root / "annotations").mkdir(parents=True)
    (root / "audio_mono-mic").mkdir()
    (root / "annotations" / "track.jams").write_text("{}", encoding="utf-8")
    (root / "audio_mono-mic" / "track.wav").write_bytes(b"RIFF")
    monkeypatch.setattr(benchmark_v2, "GUITARSET_ROOT", root)
    # A one-track fixture stands in for the 360-track release in this test.
    monkeypatch.setattr(benchmark_v2, "GUITARSET_TRACK_COUNT", 1)

    def forbidden_fetch(*_args):
        pytest.fail("a complete GuitarSet must not trigger a download")

    monkeypatch.setattr(benchmark_v2, "_fetch", forbidden_fetch)
    assert ensure_guitarset() == root


def test_ensure_guitarset_rejects_partial_install(monkeypatch, tmp_path: Path):
    root = tmp_path / "guitarset"
    (root / "annotations").mkdir(parents=True)
    (root / "audio_mono-mic").mkdir()
    (root / "annotations" / "track.jams").write_text("{}", encoding="utf-8")
    (root / "audio_mono-mic" / "track.wav").write_bytes(b"RIFF")
    monkeypatch.setattr(benchmark_v2, "GUITARSET_ROOT", root)

    fetched: list[str] = []

    def fake_fetch(url: str, _destination: Path) -> None:
        fetched.append(url)
        raise GuitarSetUnavailable("download attempted for missing tracks")

    monkeypatch.setattr(benchmark_v2, "_fetch", fake_fetch)
    with pytest.raises(GuitarSetUnavailable, match="download attempted"):
        ensure_guitarset()
    assert len(fetched) >= 1  # one JAMS + one WAV is not a complete install


# --- the in-runner v2 engine adapter ---------------------------------------


def test_only_v2_engine_passes_nnls_decimation(monkeypatch, tmp_path: Path):
    import numpy as np

    from server.features import FeatureSet

    wav = tmp_path / "tone.wav"
    wav.write_bytes(b"WAV")
    seen: list[int] = []

    def fake(_path, _config, nnls_decimate=1):
        seen.append(nnls_decimate)
        chroma = np.tile(np.eye(12)[0], (20, 1)).T
        return FeatureSet(chroma, chroma.copy(), np.arange(20) * 0.1, 0.0, np.zeros(20))

    monkeypatch.setattr(benchmark_v2, "compute_features", fake)
    monkeypatch.setattr(benchmark_v2, "estimate_beats", lambda *_args, **_kwargs: [0.0])
    monkeypatch.setattr(
        benchmark_v2, "estimate_key_regions", lambda *_args, **_kwargs: []
    )

    benchmark_v2.NNLSV2Engine().analyze(wav)
    assert seen == [2]


def test_v2_engine_carries_rich_evidence(monkeypatch, tmp_path: Path):
    """Wiring only: the already-tested feature/key/decoder stages stay intact."""
    import numpy as np

    from server.benchmark_v2 import NNLSV2Engine
    from server.features import FeatureSet

    wav = tmp_path / "tone.wav"
    _write_wav(wav)
    monkeypatch.setattr(
        benchmark_v2,
        "compute_features",
        lambda _path, _config, **_kwargs: FeatureSet(
            chroma=np.tile(np.eye(12)[0], (20, 1)).T,
            bass_chroma=np.tile(np.eye(12)[0], (20, 1)).T,
            times=np.arange(20) * 0.1,
            tuning_cents=0.0,
            harmonic_change=np.zeros(20),
        ),
    )
    monkeypatch.setattr(
        benchmark_v2.align,
        "beat_grid",
        lambda _path: pytest.fail("v2 must use the measured beat method"),
    )
    monkeypatch.setattr(
        benchmark_v2,
        "estimate_beats",
        lambda _path, method="track": [0.0, 0.5, 1.0],
    )

    result = NNLSV2Engine().analyze(wav)

    assert result.engine == "nnls_v2"
    assert result.engine_version == "2.1"
    assert result.segments
    assert result.key is not None
    assert result.key_regions
    assert result.match_strength is not None
    assert len(result.match_strength) == len(result.segments)
    assert all(0.0 <= strength <= 1.0 for strength in result.match_strength)


def test_comparison_factories_ignore_the_feature_flag(monkeypatch, tmp_path: Path):
    """Legacy stays legacy under the documented REA_CHORD_ENGINE=nnls_v2 opt-in."""
    from server.tuning import TuningConfig

    monkeypatch.setattr(engine_module, "_ENGINE_NAME", "nnls_v2")
    assert engine_module.get_engine().name == "nnls_v2"
    monkeypatch.setattr(benchmark_v2.cache, "CACHE_DIR", tmp_path / "cache")
    wav = tmp_path / "tone.wav"
    _write_wav(wav)

    factories = benchmark_v2.comparison_factories()
    assert set(factories) == {"legacy", "nnls_v2"}
    legacy_factory, _ = factories["legacy"]
    v2_factory, _ = factories["nnls_v2"]
    legacy_engine, v2_engine = legacy_factory(), v2_factory()
    assert (legacy_engine.name, v2_engine.name) == ("legacy", "nnls_v2")

    config = TuningConfig()
    legacy_key = benchmark_v2.cache.cache_key(
        wav, legacy_engine.name, getattr(legacy_engine, "engine_version", "1"), config
    )
    v2_key = benchmark_v2.cache.cache_key(
        wav, v2_engine.name, getattr(v2_engine, "engine_version", "2"), config
    )
    assert legacy_key != v2_key

    # Distinct engines yield distinct results under distinct cache keys even
    # though the selected production engine is nnls_v2 during this test.
    def distinct_analyze(self, _path: Path) -> AnalysisResult:
        return AnalysisResult(
            segments=[ChordSegment(start=0.0, end=1.0, chord="C", confidence=1.0)],
            instrument="guitar",
            model="baseline",
            engine=self.name,
            engine_version=getattr(self, "engine_version", "1"),
        )

    monkeypatch.setattr(engine_module.LegacyEngine, "analyze", distinct_analyze)
    monkeypatch.setattr(benchmark_v2.NNLSV2Engine, "analyze", distinct_analyze)
    legacy_result = benchmark_v2._analysed(wav, legacy_factory, "legacy", config)
    v2_result = benchmark_v2._analysed(wav, v2_factory, "nnls_v2", config)
    assert legacy_result.engine == "legacy" and v2_result.engine == "nnls_v2"
    assert legacy_result != v2_result
    assert benchmark_v2.cache.read_cached(legacy_key) == legacy_result
    assert benchmark_v2.cache.read_cached(v2_key) == v2_result


# --- BTC opt-in comparison and promotion gate -------------------------------


def test_comparison_factories_omit_btc_without_checkpoint(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
):
    """A missing checkpoint keeps the A/B pair unchanged, whatever the flag is."""
    monkeypatch.delenv("ZCHORD_BTC_CHECKPOINT", raising=False)
    monkeypatch.setattr(benchmark_v2, "BTC_DEFAULT_CHECKPOINT", tmp_path / "absent.pt")
    monkeypatch.setattr(engine_module, "_ENGINE_NAME", "btc")

    factories = benchmark_v2.comparison_factories()

    assert set(factories) == {"legacy", "nnls_v2"}
    assert factories["legacy"][0] is engine_module.LegacyEngine
    assert factories["legacy"][1] == "1"
    assert factories["nnls_v2"][0] is benchmark_v2.NNLSV2Engine
    assert factories["nnls_v2"][1] == "2.1"


def test_comparison_factories_include_btc_with_stub_checkpoint(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
):
    """An existing ZCHORD_BTC_CHECKPOINT adds BTC without loading its weights."""
    checkpoint = tmp_path / "btc-stub.pt"
    checkpoint.write_bytes(b"not loaded during this test")
    monkeypatch.setenv("ZCHORD_BTC_CHECKPOINT", str(checkpoint))
    monkeypatch.setattr(engine_module, "_ENGINE_NAME", "legacy")

    factories = benchmark_v2.comparison_factories()

    assert set(factories) == {"legacy", "nnls_v2", "btc", "hybrid"}
    assert factories["btc"][1] == "btc-sl-1"
    assert factories["btc"][0]().name == "btc"
    assert factories["hybrid"][1] == "hybrid-1"
    assert factories["hybrid"][0]().name == "hybrid"


def test_promotion_gate_accepts_brief_example():
    """Three pp raw gain with a 0.5 pp recall loss clears the design thresholds."""
    results = {
        "legacy": {
            "raw_vocabulary_accuracy": 0.70,
            "transition_recall": 0.80,
            "false_changes_per_minute": 10.0,
            "timestamp_median_ms": 200.0,
        },
        "btc": {
            "raw_vocabulary_accuracy": 0.73,
            "transition_recall": 0.795,
            "false_changes_per_minute": 10.0,
            "timestamp_median_ms": 200.0,
        },
    }

    assert benchmark_v2.promotion_gate(results) is True


def test_promotion_gate_accepts_exact_boundaries():
    """At least +2 pp raw and at most -1 pp recall are sufficient."""
    results = {
        "legacy": {
            "raw_vocabulary_accuracy": 0.70,
            "transition_recall": 0.80,
            "false_changes_per_minute": 10.0,
            "timestamp_median_ms": 200.0,
        },
        "btc": {
            "raw_vocabulary_accuracy": 0.72,
            "transition_recall": 0.79,
            "false_changes_per_minute": 10.0,
            "timestamp_median_ms": 200.0,
        },
    }

    assert benchmark_v2.promotion_gate(results) is True


def test_promotion_gate_accepts_exact_two_pp_boundary_at_other_baselines():
    """Binary float noise must not reject a true two-decimal 0.68 -> 0.70 gain."""
    results = {
        "legacy": {
            "raw_vocabulary_accuracy": 0.68,
            "transition_recall": 0.80,
            "false_changes_per_minute": 10.0,
            "timestamp_median_ms": 200.0,
        },
        "btc": {
            "raw_vocabulary_accuracy": 0.70,
            "transition_recall": 0.80,
            "false_changes_per_minute": 10.0,
            "timestamp_median_ms": 200.0,
        },
    }

    assert benchmark_v2.promotion_gate(results) is True


def test_promotion_gate_rejects_float_noise_below_two_pp_gain():
    """0.13999999999999998 over 0.12 is not a true two-decimal 2 pp gain."""
    results = {
        "legacy": {"raw_vocabulary_accuracy": 0.12, "transition_recall": 0.80},
        "btc": {
            "raw_vocabulary_accuracy": 0.13999999999999998,
            "transition_recall": 0.80,
        },
    }

    assert benchmark_v2.promotion_gate(results) is False


@pytest.mark.parametrize(
    "btc_metrics",
    [
        {"raw_vocabulary_accuracy": 0.71, "transition_recall": 0.80},
        {"raw_vocabulary_accuracy": 0.73, "transition_recall": 0.78},
    ],
    ids=["one-pp-gain", "two-pp-recall-loss"],
)
def test_promotion_gate_rejects_small_gain_or_large_regression(btc_metrics: dict):
    """One pp gain and two pp recall loss must never promote BTC."""
    results = {
        "legacy": {"raw_vocabulary_accuracy": 0.70, "transition_recall": 0.80},
        "btc": btc_metrics,
    }

    assert benchmark_v2.promotion_gate(results) is False


def test_promotion_gate_rejects_blocked_metrics():
    """A blocked comparison has no numbers to promote on."""
    results = {
        "legacy": {"raw_vocabulary_accuracy": 0.70, "transition_recall": 0.80},
        "btc": {"raw_vocabulary_accuracy": None, "transition_recall": None},
    }

    assert benchmark_v2.promotion_gate(results) is False


def test_promotion_gate_reads_run_comparison_metric_shape():
    """The gate works on the real harness result, not only on flat metrics."""
    results = {
        "legacy": {
            "modes": {
                "intermediate": {
                    "metrics": {
                        "raw_vocabulary_accuracy": 0.70,
                        "transition_recall": 0.80,
                        "false_changes_per_minute": 10.0,
                        "timestamp_median_ms": 200.0,
                    }
                }
            }
        },
        "btc": {
            "modes": {
                "intermediate": {
                    "metrics": {
                        "raw_vocabulary_accuracy": 0.73,
                        "transition_recall": 0.795,
                        "false_changes_per_minute": 10.0,
                        "timestamp_median_ms": 200.0,
                    }
                }
            }
        },
    }

    assert benchmark_v2.promotion_gate(results) is True


def test_promotion_gate_requires_well_formed_intermediate_metrics():
    """Malformed mode data and a non-required mode must not promote anything."""
    legacy = {
        "modes": {
            "intermediate": {
                "metrics": {"raw_vocabulary_accuracy": 0.70, "transition_recall": 0.80}
            }
        }
    }
    strong = {"raw_vocabulary_accuracy": 0.73, "transition_recall": 0.795}

    malformed = {"legacy": legacy, "btc": {"modes": {"intermediate": {"metrics": ["oops"]}}}}
    wrong_mode = {"legacy": legacy, "btc": {"modes": {"beginner": {"metrics": strong}}}}

    assert benchmark_v2.promotion_gate(malformed) is False
    assert benchmark_v2.promotion_gate(wrong_mode) is False


def test_blocked_report_records_gate_and_guitarset_only_scope(
    tmp_path: Path, stub_engines: None
):
    """A blocked run states the gate outcome without inventing an accuracy."""
    audio_dir = tmp_path / "empty-audio"
    annotation_dir = tmp_path / "empty-annotations"
    audio_dir.mkdir()
    annotation_dir.mkdir()

    result = run_comparison(audio_dir, annotation_dir, tmp_path, ["intermediate"])
    report = (tmp_path / "accuracy-v2.md").read_text(encoding="utf-8")

    assert all(
        entry["status"] == "blocked"
        for name, entry in result.items()
        if name != "beats"
    )
    assert result["beats"]["track"]["tracks"] == 0
    assert "GuitarSet" in report
    assert "only corpus" in report.lower()
    assert "opt-in" in report.lower()
    assert "promotion gate" in report.lower()
    assert "NOT PROMOTED" in report
    assert "accuracy-v2-decision.md" in report  # generated reruns keep the pointer


def test_report_shows_hybrid_table_when_a_checkpoint_is_available(
    paired_dirs, tmp_path, monkeypatch, stub_engines
):
    audio_dir, annotation_dir = paired_dirs
    from server import btc_engine, hybrid_engine

    monkeypatch.setattr(btc_engine, "BTCEngine", lambda: _StubEngine("btc", "D"))
    monkeypatch.setattr(hybrid_engine, "HybridEngine", lambda: _StubEngine("hybrid", "G"))
    checkpoint = tmp_path / "btc.pt"
    checkpoint.write_bytes(b"stub")
    monkeypatch.setattr(benchmark_v2, "BTC_DEFAULT_CHECKPOINT", checkpoint)

    run_comparison(audio_dir, annotation_dir, tmp_path, ["intermediate"])
    report = (tmp_path / "accuracy-v2.md").read_text(encoding="utf-8")
    assert "### hybrid — ok" in report


def test_report_discloses_harte_normalization_limitation(
    paired_dirs, tmp_path, stub_engines
):
    run_comparison(*paired_dirs, tmp_path, ["intermediate"])
    report = (tmp_path / "accuracy-v2.md").read_text(encoding="utf-8")
    assert "Harte normalization" in report


def test_main_summarizes_engines_without_a_beats_status(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(benchmark_v2, "ROOT", tmp_path)
    monkeypatch.setattr(
        benchmark_v2,
        "run_comparison",
        lambda *args, **kwargs: {
            "legacy": {"status": "ok"},
            "beats": {
                "track": {"tracks": 0, "median": None},
                "plp": {"tracks": 0, "median": None},
            },
        },
    )
    benchmark_v2.main()
    assert "legacy=ok" in capsys.readouterr().out


def test_gate_requires_false_changes_and_timestamp_non_regression():
    base = {
        "raw_vocabulary_accuracy": 0.10,
        "transition_recall": 0.80,
        "false_changes_per_minute": 10.0,
        "timestamp_median_ms": 200.0,
    }
    cand = {**base, "raw_vocabulary_accuracy": 0.13}
    assert benchmark_v2.promotion_gate(
        {
            "legacy": {"modes": {"intermediate": {"metrics": base}}},
            "btc": {"modes": {"intermediate": {"metrics": cand}}},
        }
    ) is True
    worse = {**cand, "false_changes_per_minute": 10.1}
    assert benchmark_v2.promotion_gate(
        {
            "legacy": {"modes": {"intermediate": {"metrics": base}}},
            "btc": {"modes": {"intermediate": {"metrics": worse}}},
        }
    ) is False


def test_gate_accepts_any_candidate_engine_not_only_btc():
    base = {
        "raw_vocabulary_accuracy": 0.10,
        "transition_recall": 0.80,
        "false_changes_per_minute": 10.0,
        "timestamp_median_ms": 200.0,
    }
    cand = {**base, "raw_vocabulary_accuracy": 0.12}
    results = {
        "legacy": {"modes": {"intermediate": {"metrics": base}}},
        "hybrid": {"modes": {"intermediate": {"metrics": cand}}},
    }
    assert benchmark_v2.promotion_gate(results) is True
