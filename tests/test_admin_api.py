"""Read-only admin API: license status, blocked reports, per-track comparison."""

from __future__ import annotations

import json
import wave
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from server import benchmark_v2, cache
from server.app import app
from server.error_analysis import ERROR_BUCKETS
from server.metrics_v2 import METRIC_NAMES
from server.schemas import AnalysisResult, ChordSegment
from server.tuning import TuningConfig


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


def _report(status: str = "OK", engine_status: str = "ok") -> str:
    """A rendered benchmark report with one measured and one blocked metric."""
    if engine_status == "ok":
        rows = [
            "| root_accuracy | 0.8123 | 0.7000 | 0.8123, 0.9000 | — |",
            "| key_accuracy | BLOCKED | BLOCKED | — | BLOCKED (no global key annotation) |",
        ]
        tracks = 2
    else:
        rows = [
            f"| {name} | BLOCKED | BLOCKED | — | "
            "BLOCKED (no paired audio and annotation tracks available) |"
            for name in METRIC_NAMES
        ]
        tracks = 0
    buckets = ", ".join(
        f"{name}={2 if name == 'wrong_root' else 0}" for name in ERROR_BUCKETS
    )
    return "\n".join(
        [
            "# Accuracy v2 — legacy vs nnls_v2",
            "",
            f"Status: **{status}**",
            "",
            "## Mode: beginner",
            "",
            f"### legacy — {engine_status} ({tracks} tracks)",
            "",
            "| metric | median | min | per-annotator | status |",
            "|---|---|---|---|---|",
            *rows,
            "",
            f"Error buckets: {buckets}",
            "",
        ]
    )


def _write_dataset(root: Path) -> Path:
    """One GuitarSet-shaped WAV/JAMS pair with two human annotators."""
    audio_dir = root / benchmark_v2.GUITARSET_AUDIO
    annotation_dir = root / benchmark_v2.GUITARSET_ANNOTATIONS
    audio_dir.mkdir(parents=True, exist_ok=True)
    annotation_dir.mkdir(parents=True, exist_ok=True)
    wav = audio_dir / "track1.wav"
    with wave.open(str(wav), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(22050)
        handle.writeframes(b"\x00\x00" * 2205)
    document = {
        "file_metadata": {"title": "track1", "license": "CC BY 4.0"},
        "annotations": [
            {
                "namespace": "chord_harte",
                "annotation_metadata": {"annotator": {"id": "A1"}},
                "data": [
                    {"time": 0.0, "duration": 1.0, "value": "C:maj"},
                    {"time": 1.0, "duration": 1.0, "value": "G:maj"},
                ],
            },
            {
                "namespace": "chord_harte",
                "annotation_metadata": {"annotator": {"id": "A2"}},
                "data": [
                    {"time": 0.0, "duration": 1.0, "value": "C:maj"},
                    {"time": 1.0, "duration": 1.0, "value": "Am:min"},
                ],
            },
        ],
    }
    (annotation_dir / "track1.jams").write_text(
        json.dumps(document), encoding="utf-8"
    )
    return wav


def _write_cache(wav: Path, engine: str, version: str, chord: str) -> None:
    analysis = AnalysisResult(
        segments=[
            ChordSegment(start=0.0, end=1.0, chord="C", confidence=1.0),
            ChordSegment(start=1.0, end=2.0, chord=chord, confidence=1.0),
        ],
        instrument="guitar",
        model="baseline",
        engine=engine,
        engine_version=version,
    )
    key = cache.cache_key(wav, engine, version, TuningConfig())
    cache.write_cached(key, analysis)


# --- pinned brief test ------------------------------------------------------


def test_admin_datasets_marks_license_status(client):
    payload = client.get("/api/admin/datasets").json()
    assert any(item["name"] == "casd" and item["commercial_ok"] is False for item in payload)


# --- datasets ---------------------------------------------------------------


def test_admin_datasets_expose_license_provenance_and_status(client):
    items = {item["name"]: item for item in client.get("/api/admin/datasets").json()}
    assert {"guitarset", "billboard", "choco", "casd", "isophonics"} <= items.keys()
    assert items["guitarset"]["license"] == "CC BY 4.0"
    assert items["guitarset"]["status"] == "ok"
    assert items["billboard"]["status"] == "annotation_only"
    assert items["choco_casd"]["commercial_ok"] is False
    assert items["casd"]["status"] == "blocked"
    assert "non-commercial" in items["casd"]["reason"].lower()
    assert items["isophonics"]["license"] == "unresolved"
    assert "license" in items["isophonics"]["reason"].lower()
    for item in items.values():
        assert isinstance(item["audio_available"], bool)
        assert item["citation"] and item["source_url"].startswith("https://")


# --- metrics ----------------------------------------------------------------


def test_admin_metrics_blocked_without_report(client, tmp_path, monkeypatch):
    monkeypatch.setattr("server.app.ADMIN_REPORT_PATH", tmp_path / "absent.md")
    response = client.get("/api/admin/metrics")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "blocked"
    assert "report" in payload["reason"].lower()
    assert payload["metrics"] == {}


def test_admin_metrics_parse_values_and_blocked_cells(client, tmp_path, monkeypatch):
    path = tmp_path / "accuracy-v2.md"
    path.write_text(_report(), encoding="utf-8")
    monkeypatch.setattr("server.app.ADMIN_REPORT_PATH", path)

    payload = client.get("/api/admin/metrics").json()
    assert payload["status"] == "ok"
    assert payload["engines"] == ["legacy"]
    assert payload["modes"] == ["beginner"]
    entry = payload["metrics"]["legacy"]["beginner"]
    assert entry["status"] == "ok" and entry["tracks"] == 2
    root = entry["values"]["root_accuracy"]
    assert root["median"] == 0.8123
    assert root["min"] == 0.7
    assert root["per_annotator"] == [0.8123, 0.9]
    assert root["blocked"] is False
    key = entry["values"]["key_accuracy"]
    assert key["median"] is None and key["blocked"] is True
    assert key["reason"] == "no global key annotation"


def test_admin_multi_mode_report_has_no_server_error(client, tmp_path, monkeypatch):
    """A real report has blank lines between modes and several engines."""
    lines = ["Status: **BLOCKED**"]
    for mode in ("beginner", "intermediate"):
        lines.extend([f"## Mode: {mode}", ""])
        for engine in ("legacy", "nnls_v2"):
            lines.extend(
                [
                    f"### {engine} — blocked (0 tracks)",
                    "",
                    "| metric | median | min | per-annotator | status |",
                    "|---|---|---|---|---|",
                    "| root_accuracy | BLOCKED | BLOCKED | — | "
                    "BLOCKED (no paired audio and annotation tracks available) |",
                    "",
                    f"Error buckets: {', '.join(f'{b}=0' for b in ERROR_BUCKETS)}",
                    "",
                ]
            )
    path = tmp_path / "accuracy-v2.md"
    path.write_text("\n".join(lines), encoding="utf-8")
    monkeypatch.setattr("server.app.ADMIN_REPORT_PATH", path)

    metrics = client.get("/api/admin/metrics").json()
    assert metrics["status"] == "blocked"
    assert metrics["modes"] == ["beginner", "intermediate"]
    assert metrics["engines"] == ["legacy", "nnls_v2"]
    assert set(metrics["metrics"]["nnls_v2"]) == {"beginner", "intermediate"}
    errors = client.get("/api/admin/errors").json()
    assert errors["status"] == "blocked"
    assert set(errors["counts"]["nnls_v2"]) == {"beginner", "intermediate"}


def test_admin_report_status_blocked_if_any_engine_blocked(
    client, tmp_path, monkeypatch
):
    scored = _report(status="OK", engine_status="ok")
    blocked = _report(status="BLOCKED", engine_status="blocked").replace(
        "### legacy — blocked (0 tracks)", "### nnls_v2 — blocked (0 tracks)"
    )
    path = tmp_path / "accuracy-v2.md"
    path.write_text(scored + "\n" + blocked, encoding="utf-8")
    monkeypatch.setattr("server.app.ADMIN_REPORT_PATH", path)

    payload = client.get("/api/admin/metrics").json()
    assert payload["status"] == "blocked"
    assert "no paired audio" in payload["reason"]
    assert payload["engines"] == ["legacy", "nnls_v2"]
    values = payload["metrics"]["legacy"]["beginner"]["values"]
    assert values["root_accuracy"]["median"] == 0.8123
    assert client.get("/api/admin/errors").json()["status"] == "blocked"


def test_admin_metrics_blocked_report_has_no_numbers(client, tmp_path, monkeypatch):
    path = tmp_path / "accuracy-v2.md"
    path.write_text(
        _report(status="BLOCKED", engine_status="blocked"), encoding="utf-8"
    )
    monkeypatch.setattr("server.app.ADMIN_REPORT_PATH", path)

    payload = client.get("/api/admin/metrics").json()
    assert payload["status"] == "blocked"
    assert payload["reason"]
    values = payload["metrics"]["legacy"]["beginner"]["values"]
    assert values
    assert all(value["median"] is None and value["blocked"] for value in values.values())


# --- errors -----------------------------------------------------------------


def test_admin_errors_blocked_without_report(client, tmp_path, monkeypatch):
    monkeypatch.setattr("server.app.ADMIN_REPORT_PATH", tmp_path / "absent.md")
    payload = client.get("/api/admin/errors").json()
    assert payload["status"] == "blocked"
    assert payload["buckets"] == list(ERROR_BUCKETS)
    assert payload["counts"] == {}


def test_admin_errors_expose_bucket_counts(client, tmp_path, monkeypatch):
    path = tmp_path / "accuracy-v2.md"
    path.write_text(_report(), encoding="utf-8")
    monkeypatch.setattr("server.app.ADMIN_REPORT_PATH", path)

    payload = client.get("/api/admin/errors").json()
    assert payload["status"] == "ok"
    counts = payload["counts"]["legacy"]["beginner"]
    assert counts["wrong_root"] == 2
    assert counts["key"] == 0
    assert all(count is not None for count in counts.values())


# --- per-track comparison ---------------------------------------------------


@pytest.mark.parametrize(
    "encoded_id",
    ["..%2Fescape", "%2E%2E", "bad%20id", "%2Fabs", "a" * 129],
)
def test_admin_compare_rejects_invalid_track_id(client, encoded_id):
    response = client.get(f"/api/admin/compare/{encoded_id}")
    assert response.status_code == 400


def test_admin_compare_blocks_when_dataset_missing(client, tmp_path, monkeypatch):
    monkeypatch.setattr(benchmark_v2, "GUITARSET_ROOT", tmp_path / "guitarset")
    response = client.get("/api/admin/compare/valid-track")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "blocked"
    assert "guitarset" in payload["reason"].lower()
    assert payload["annotations"] == []
    assert payload["engines"] == {}


def test_admin_compare_blocks_on_cache_miss_without_analysing(
    client, tmp_path, monkeypatch
):
    root = tmp_path / "guitarset"
    wav = _write_dataset(root)
    monkeypatch.setattr(cache, "CACHE_DIR", tmp_path / "cache")
    monkeypatch.setattr(benchmark_v2, "GUITARSET_ROOT", root)
    before = {path for path in tmp_path.rglob("*")}

    payload = client.get("/api/admin/compare/track1").json()
    assert payload["status"] == "blocked"
    assert "no cached analysis" in payload["reason"]
    assert all(
        engine["reason"] == "no cached analysis for this track"
        for engine in payload["engines"].values()
    )
    assert wav.is_file()
    assert {path for path in tmp_path.rglob("*")} == before


def test_admin_compare_uses_cached_analyses_and_preserves_annotators(
    client, tmp_path, monkeypatch
):
    root = tmp_path / "guitarset"
    wav = _write_dataset(root)
    cache_dir = tmp_path / "cache"
    monkeypatch.setattr(cache, "CACHE_DIR", cache_dir)
    monkeypatch.setattr(benchmark_v2, "GUITARSET_ROOT", root)
    _write_cache(wav, "legacy", "1", "G")
    _write_cache(wav, "nnls_v2", "2.1", "Am")
    before = {path for path in tmp_path.rglob("*")}

    response = client.get("/api/admin/compare/track1")
    assert response.status_code == 200, response.text
    payload = response.json()

    assert payload["status"] == "ok"
    assert payload["track_id"] == "track1"
    assert [item["annotator_id"] for item in payload["annotations"]] == ["A1", "A2"]
    assert payload["annotations"][0]["original_label"] == "C:maj | G:maj"
    legacy = payload["engines"]["legacy"]
    assert legacy["status"] == "ok"
    assert [segment["chord"] for segment in legacy["segments"]] == ["C", "G"]
    assert len(legacy["timeline"]) == 2
    assert legacy["timeline"][0]["frames"][0]["predicted"] == "C"
    assert legacy["timeline"][0]["frames"][0]["annotated"] == "C"
    assert len(legacy["metrics"]["per_annotator"]) == 2
    assert legacy["errors"]["wrong_root"]
    assert payload["engines"]["nnls_v2"]["segments"][1]["chord"] == "Am"
    assert {path for path in tmp_path.rglob("*")} == before  # read-only


def test_admin_compare_legacy_is_not_the_selected_engine(client, tmp_path, monkeypatch):
    """The documented nnls_v2 opt-in must not relabel v2 results as legacy."""
    import server.engine as engine_module

    monkeypatch.setattr(engine_module, "_ENGINE_NAME", "nnls_v2")
    assert engine_module.get_engine().name == "nnls_v2"
    root = tmp_path / "guitarset"
    wav = _write_dataset(root)
    monkeypatch.setattr(cache, "CACHE_DIR", tmp_path / "cache")
    monkeypatch.setattr(benchmark_v2, "GUITARSET_ROOT", root)
    _write_cache(wav, "legacy", "1", "G")
    _write_cache(wav, "nnls_v2", "2.1", "Am")

    payload = client.get("/api/admin/compare/track1").json()

    assert payload["status"] == "ok"
    assert payload["engines"]["legacy"]["engine"] == "legacy"
    assert payload["engines"]["legacy"]["segments"][1]["chord"] == "G"
    assert payload["engines"]["nnls_v2"]["segments"][1]["chord"] == "Am"


def test_admin_compare_one_cached_engine_still_blocks_overall(
    client, tmp_path, monkeypatch
):
    """A scored engine must not hide another engine's blocked result."""
    root = tmp_path / "guitarset"
    wav = _write_dataset(root)
    monkeypatch.setattr(cache, "CACHE_DIR", tmp_path / "cache")
    monkeypatch.setattr(benchmark_v2, "GUITARSET_ROOT", root)
    _write_cache(wav, "legacy", "1", "G")  # nnls_v2 deliberately has no cache

    payload = client.get("/api/admin/compare/track1").json()
    assert payload["status"] == "blocked"
    assert payload["reason"] is not None
    assert "nnls_v2" in payload["reason"]
    assert "no cached analysis for this track" in payload["reason"]
    assert payload["engines"]["legacy"]["status"] == "ok"
    assert payload["engines"]["nnls_v2"]["status"] == "blocked"


@pytest.mark.parametrize("error", [KeyError("annotations"), TypeError("bad JAMS")])
def test_admin_compare_malformed_annotation_is_blocked_not_500(
    client, tmp_path, monkeypatch, error
):
    root = tmp_path / "guitarset"
    wav = _write_dataset(root)
    monkeypatch.setattr(cache, "CACHE_DIR", tmp_path / "cache")
    monkeypatch.setattr(benchmark_v2, "GUITARSET_ROOT", root)
    _write_cache(wav, "legacy", "1", "G")
    import server.importer as importer

    def broken(path):
        raise error

    monkeypatch.setattr(importer, "import_annotations", broken)

    response = client.get("/api/admin/compare/track1")
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["status"] == "blocked"
    assert payload["annotations"] == []
    assert payload["engines"] == {}
    assert "no usable annotation" in payload["reason"]


def test_admin_compare_engine_exception_is_generic_and_shape_consistent(
    client, tmp_path, monkeypatch, caplog
):
    root = tmp_path / "guitarset"
    _write_dataset(root)
    monkeypatch.setattr(cache, "CACHE_DIR", tmp_path / "cache")
    monkeypatch.setattr(benchmark_v2, "GUITARSET_ROOT", root)
    # legacy stays a plain cache miss, so both blocked shapes can be compared.

    secret = "/private/opencode/internal-details"

    def broken_engine():
        raise RuntimeError(f"factory exploded at {secret}")

    monkeypatch.setattr(benchmark_v2, "NNLSV2Engine", broken_engine)

    response = client.get("/api/admin/compare/track1")
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["status"] == "blocked"
    assert "nnls_v2: comparison unavailable" in payload["reason"]
    blocked = payload["engines"]["nnls_v2"]
    cache_miss = payload["engines"]["legacy"]
    assert set(blocked) == set(cache_miss)
    assert blocked["engine"] and blocked["engine_version"]
    assert blocked["segments"] == [] and blocked["timeline"] == []
    assert blocked["metrics"] is None and blocked["errors"] == {}
    assert secret not in json.dumps(payload)  # no internal detail escapes
    assert secret in caplog.text  # but it is logged server-side
