"""Committed, deterministic GuitarSet train/validation/test split manifests.

Splits are files, not hints: ``data/splits/{train,validation,test}.json`` list
every track id with the SHA-256 of its JAMS annotation file. A track's split is
derived from the first eight hex digits of ``sha256("guitarset/<track_id>")``
modulo 100: 0-69 train, 70-79 validation, 80-99 test. The assignment is stable
across machines and needs no download, and :func:`load_splits` refuses to load a
manifest whose entries disagree with that rule or with one another.

No audio, annotation content or model output is needed to assign a split, so
the manifests can be committed and checked before GuitarSet is installed. The
file hashes are provenance for the JAMS files, not content that ships here.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path

from server.config import ROOT

DATASET_NAME = "guitarset"
SCHEMA_VERSION = 1
DEFAULT_SPLITS_DIR: Path = ROOT / "data" / "splits"
SPLIT_NAMES: tuple[str, ...] = ("train", "validation", "test")

_BUCKETS = 100
_TRAIN_END = 70
_VALIDATION_END = 80
_HASH_RE = re.compile(r"^[0-9a-f]{64}$")


@dataclass(frozen=True)
class SplitManifest:
    """Track ids in each split, sorted for reproducible comparisons."""

    train: list[str]
    validation: list[str]
    test: list[str]


def split_for_track(track_id: str) -> str:
    """Return the deterministic split name for one GuitarSet track id."""
    digest = hashlib.sha256(f"{DATASET_NAME}/{track_id}".encode("utf-8")).hexdigest()
    bucket = int(digest[:8], 16) % _BUCKETS
    if bucket < _TRAIN_END:
        return "train"
    if bucket < _VALIDATION_END:
        return "validation"
    return "test"


def load_splits(path: Path = DEFAULT_SPLITS_DIR) -> SplitManifest:
    """Read and validate all three committed split manifests from ``path``.

    Every entry must carry a lowercase 64-character SHA-256 and be assigned to
    the split named by its file. Missing, malformed, duplicated or overlapping
    entries are refused rather than silently ignored: the held-out test set is
    load-bearing for every later fitting and tuning run.
    """
    directory = Path(path)
    loaded: dict[str, list[str]] = {}
    for name in SPLIT_NAMES:
        manifest_file = directory / f"{name}.json"
        if not manifest_file.is_file():
            raise ValueError(f"missing split manifest {manifest_file}")
        try:
            document = json.loads(manifest_file.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise ValueError(f"invalid split manifest {manifest_file}: {exc}") from exc
        if not isinstance(document, dict):
            raise ValueError(f"{manifest_file}: expected a JSON object")
        if document.get("dataset") != DATASET_NAME:
            raise ValueError(f"{manifest_file}: dataset must be {DATASET_NAME!r}")
        if document.get("version") != SCHEMA_VERSION:
            raise ValueError(f"{manifest_file}: unsupported schema version")
        if document.get("split") != name:
            raise ValueError(
                f"{manifest_file}: split label {document.get('split')!r} "
                f"does not match {name!r}"
            )
        tracks = document.get("tracks")
        if not isinstance(tracks, list) or not tracks:
            raise ValueError(f"{manifest_file}: 'tracks' must be a non-empty list")
        track_ids: list[str] = []
        for entry in tracks:
            if not isinstance(entry, dict):
                raise ValueError(f"{manifest_file}: each track must be an object")
            track_id, digest = entry.get("track_id"), entry.get("sha256")
            if not isinstance(track_id, str) or not track_id.strip():
                raise ValueError(f"{manifest_file}: invalid track id {track_id!r}")
            if not isinstance(digest, str) or not _HASH_RE.fullmatch(digest):
                raise ValueError(f"{manifest_file}: invalid sha256 for {track_id!r}")
            assigned = split_for_track(track_id)
            if assigned != name:
                raise ValueError(
                    f"{manifest_file}: track {track_id!r} has hash assignment "
                    f"{assigned!r}"
                )
            track_ids.append(track_id)
        if len(set(track_ids)) != len(track_ids):
            raise ValueError(f"{manifest_file}: duplicate track ids")
        loaded[name] = sorted(track_ids)

    all_ids = [track_id for name in SPLIT_NAMES for track_id in loaded[name]]
    if len(set(all_ids)) != len(all_ids):
        raise ValueError("splits overlap: a track appears in more than one manifest")
    return SplitManifest(
        train=loaded["train"], validation=loaded["validation"], test=loaded["test"]
    )
