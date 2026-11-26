"""Committed GuitarSet splits: deterministic assignment, hashes, no overlap."""

import hashlib
import json
import re
from pathlib import Path

import pytest

from server.splits import (
    DATASET_NAME,
    DEFAULT_SPLITS_DIR,
    SCHEMA_VERSION,
    SplitManifest,
    load_splits,
    split_for_track,
)

SPLITS = ("train", "validation", "test")
_HASH = re.compile(r"^[0-9a-f]{64}$")


def _write_manifest(
    directory: Path, split: str, track_ids: list[str], *, sha256: str | None = None
) -> None:
    payload = {
        "dataset": DATASET_NAME,
        "version": SCHEMA_VERSION,
        "split": split,
        "tracks": [
            {
                "track_id": track_id,
                "sha256": sha256 or hashlib.sha256(track_id.encode()).hexdigest(),
            }
            for track_id in track_ids
        ],
    }
    (directory / f"{split}.json").write_text(json.dumps(payload), encoding="utf-8")


def _fixture_ids(*wanted: str, count: int = 2) -> dict[str, list[str]]:
    """Find deterministic fixture ids belonging to each wanted split."""
    found: dict[str, list[str]] = {name: [] for name in wanted}
    for number in range(10_000):
        track_id = f"fixture-track-{number}"
        split = split_for_track(track_id)
        if split in found and len(found[split]) < count:
            found[split].append(track_id)
        if all(len(ids) == count for ids in found.values()):
            return found
    raise AssertionError("no deterministic fixture ids found")


def test_load_splits_reads_committed_manifests():
    manifest = load_splits(DEFAULT_SPLITS_DIR)

    assert isinstance(manifest, SplitManifest)
    assert all(getattr(manifest, name) for name in SPLITS)
    assert len(set(manifest.train + manifest.validation + manifest.test)) == 360
    assert not set(manifest.train) & set(manifest.validation)
    assert not set(manifest.train) & set(manifest.test)
    assert not set(manifest.validation) & set(manifest.test)


def test_committed_manifests_store_sha256_and_follow_hash_rule():
    manifest = load_splits(DEFAULT_SPLITS_DIR)
    for split in SPLITS:
        document = json.loads((DEFAULT_SPLITS_DIR / f"{split}.json").read_text())
        assert document["dataset"] == DATASET_NAME
        assert document["version"] == SCHEMA_VERSION
        assert document["split"] == split
        for entry in document["tracks"]:
            assert _HASH.fullmatch(entry["sha256"])
            assert split_for_track(entry["track_id"]) == split
        assert [entry["track_id"] for entry in document["tracks"]] == getattr(
            manifest, split
        )


def test_split_for_track_is_deterministic_and_hash_based():
    track_id = "03_SS1-100-C#_comp"
    bucket = int(hashlib.sha256(f"guitarset/{track_id}".encode()).hexdigest()[:8], 16) % 100
    expected = "train" if bucket < 70 else "validation" if bucket < 80 else "test"
    assert split_for_track(track_id) == expected
    assert split_for_track(track_id) == split_for_track(track_id)


def test_load_splits_rejects_missing_manifest(tmp_path: Path):
    with pytest.raises(ValueError, match="train.json"):
        load_splits(tmp_path)


def test_load_splits_rejects_invalid_sha256(tmp_path: Path):
    ids = _fixture_ids(*SPLITS)
    for split in SPLITS:
        _write_manifest(tmp_path, split, ids[split])
    _write_manifest(tmp_path, "test", ids["test"], sha256="not-a-digest")
    with pytest.raises(ValueError, match="sha256"):
        load_splits(tmp_path)


def test_load_splits_rejects_wrong_split_label(tmp_path: Path):
    ids = _fixture_ids(*SPLITS)
    for split in SPLITS:
        _write_manifest(tmp_path, split, ids[split])
    document = json.loads((tmp_path / "test.json").read_text())
    document["split"] = "train"
    (tmp_path / "test.json").write_text(json.dumps(document), encoding="utf-8")
    with pytest.raises(ValueError, match="split"):
        load_splits(tmp_path)


def test_load_splits_rejects_track_in_wrong_file(tmp_path: Path):
    ids = _fixture_ids(*SPLITS)
    for split in SPLITS:
        _write_manifest(tmp_path, split, ids[split])
    document = json.loads((tmp_path / "test.json").read_text())
    document["tracks"][0]["track_id"] = ids["train"][0]
    (tmp_path / "test.json").write_text(json.dumps(document), encoding="utf-8")
    with pytest.raises(ValueError, match="assignment"):
        load_splits(tmp_path)
