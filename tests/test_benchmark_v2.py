"""Old-vs-new benchmark runner: honest tables, blocked reports, pinned download."""

import json
import math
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
def stub_engines(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(engine_module, "get_engine", lambda: _StubEngine("legacy", "G"))
    monkeypatch.setattr(benchmark_v2, "NNLSV2Engine", lambda: _StubEngine("nnls_v2", "D"))
    # Keep the fixture analyses out of the repository's shared cache.
    monkeypatch.setattr(benchmark_v2.cache, "CACHE_DIR", Path("/tmp/opencode/zchord-test-cache"))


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
    monkeypatch.setattr(benchmark_v2, "GUITARSET_ROOT", tmp_path / "guitarset")
    monkeypatch.setitem(benchmark_v2.GUITARSET_SHA256, "annotation.zip", "0" * 64)

    def fake_fetch(url: str, destination: Path) -> None:
        destination.write_bytes(b"not the Zenodo archive")

    monkeypatch.setattr(benchmark_v2, "_fetch", fake_fetch)
    with pytest.raises(GuitarSetUnavailable, match="SHA-256"):
        ensure_guitarset()


def test_ensure_guitarset_returns_existing_installation(monkeypatch, tmp_path: Path):
    root = tmp_path / "guitarset"
    (root / "annotations").mkdir(parents=True)
    (root / "audio_mono-mic").mkdir()
    (root / "annotations" / "track.jams").write_text("{}", encoding="utf-8")
    (root / "audio_mono-mic" / "track.wav").write_bytes(b"RIFF")
    monkeypatch.setattr(benchmark_v2, "GUITARSET_ROOT", root)

    def forbidden_fetch(*_args):
        pytest.fail("an installed GuitarSet must not trigger a download")

    monkeypatch.setattr(benchmark_v2, "_fetch", forbidden_fetch)
    assert ensure_guitarset() == root


# --- the in-runner v2 engine adapter ---------------------------------------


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
        lambda _path, _config: FeatureSet(
            chroma=np.tile(np.eye(12)[0], (20, 1)).T,
            bass_chroma=np.tile(np.eye(12)[0], (20, 1)).T,
            times=np.arange(20) * 0.1,
            tuning_cents=0.0,
            harmonic_change=np.zeros(20),
        ),
    )
    monkeypatch.setattr(benchmark_v2.align, "beat_grid", lambda _path: [0.0, 0.5, 1.0])

    result = NNLSV2Engine().analyze(wav)

    assert result.engine == "nnls_v2"
    assert result.segments
    assert result.key is not None
    assert result.key_regions
    assert result.match_strength is not None
    assert len(result.match_strength) == len(result.segments)
    assert all(0.0 <= strength <= 1.0 for strength in result.match_strength)
