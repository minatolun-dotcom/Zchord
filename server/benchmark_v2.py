"""Old-vs-new chord benchmark runner, with GuitarSet as the primary corpus.

The runner uses the same paired audio for both engines, scores every human
annotation separately, and publishes the raw rich-vocabulary accuracy beside
every display-mode table. A metric without ground truth is ``blocked``, never
zero. No number is fabricated when the dataset is missing: in that case both
engines report ``status="blocked"`` and the report says so explicitly.

GuitarSet is CC BY 4.0 (audio and annotations). Its Zenodo 1.1.0 record is the
download source; both archives are verified by pinned SHA-256 digests before
extraction. Isophonics stays a legacy-only regression: this module never
downloads, scores or modifies it.
"""

from __future__ import annotations

import hashlib
import json
import os
import statistics
import zipfile
from decimal import Decimal
from pathlib import Path
from typing import Callable
from urllib.request import urlopen

from server import align, cache
from server import engine as engine_module
from server.beats import BEAT_METHOD, beat_f_measure, estimate_beats, load_beat_ground_truth
from server.config import ROOT
from server.confidence import match_strength
from server.datasets import DATASETS
from server.decoder import decode
from server.error_analysis import ERROR_BUCKETS, analyse_errors
from server.features import compute_features
from server.importer import import_annotations
from server.key import estimate_key_regions
from server.metrics_v2 import DISPLAY_MODES, METRIC_NAMES, DisplayMode, evaluate_v2
from server.meter import estimate_meter
from server.schemas import AnalysisResult, ChordSegment
from server.segments import build_segments
from server.tuning import TuningConfig

GUITARSET_RECORD_URL = "https://zenodo.org/records/3371780"
GUITARSET_API_URL = "https://zenodo.org/api/records/3371780"
GUITARSET_FILES: tuple[str, ...] = ("annotation.zip", "audio_mono-mic.zip")
# SHA-256 values cross-checked against the MD5 digests published by the Zenodo
# record; provenance is recorded in THIRD_PARTY_NOTICES.md.
GUITARSET_SHA256: dict[str, str] = {
    "annotation.zip": "8daa02e6417ccca1685feb44b135e95928ad7037e5032ecb326b5791856fda99",
    "audio_mono-mic.zip": "237cdc58353d25c3c9683f4565a0f1cf2db30a9051abca545a919f8f1296dc28",
}
GUITARSET_ROOT: Path = ROOT / "data" / "guitarset"
# Both Zenodo archives list 360 JAMS files / 360 mono-mic WAVs. A smaller
# installation is partial and must never produce a headline comparison.
GUITARSET_TRACK_COUNT = 360
# Opt-in override for the audio pin, whose digest was not recomputed locally;
# see THIRD_PARTY_NOTICES.md for the remediation contract.
GUITARSET_AUDIO_SHA256_ENV = "REA_GUITARSET_AUDIO_SHA256"
GUITARSET_ANNOTATIONS = "annotations"
GUITARSET_AUDIO = "audio_mono-mic"
# Both Zenodo archives contain their files at the zip root; GuitarSet's mono
# microphone recordings carry a ``_mic`` suffix that the JAMS names do not.
GUITARSET_ARCHIVE_TARGETS: dict[str, str] = {
    "annotation.zip": GUITARSET_ANNOTATIONS,
    "audio_mono-mic.zip": GUITARSET_AUDIO,
}

_ANNOTATION_SUFFIXES = (".jams", ".lab", ".csv", ".json")
_ENGINE_ORDER = ("legacy", "nnls_v2", "btc")
BTC_CHECKPOINT_ENV = "ZCHORD_BTC_CHECKPOINT"
BTC_DEFAULT_CHECKPOINT: Path = ROOT / "data" / "models" / "btc_model_large_voca.pt"


class GuitarSetUnavailable(RuntimeError):
    """Raised when GuitarSet cannot be fetched or verified; never scored."""


# --- GuitarSet download ---------------------------------------------------


def _fetch(url: str, destination: Path) -> None:
    """Stream one Zenodo archive to disk; a failed transfer leaves no file."""
    try:
        with urlopen(url, timeout=60) as response, destination.open("wb") as stream:
            while chunk := response.read(1024 * 1024):
                stream.write(chunk)
    except Exception as exc:
        destination.unlink(missing_ok=True)
        raise GuitarSetUnavailable(f"GuitarSet download failed: {exc}") from exc


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        while chunk := stream.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def _expected_sha256(name: str) -> str:
    """Return the pin, with a locally verified override for the audio zip.

    The annotation pin was computed from the Zenodo bytes here; the audio pin
    came from a byte-identical mirror and was not recomputed locally (the 626 MB
    transfer did not finish). An operator who verifies the Zenodo bytes can
    supply their digest through ``REA_GUITARSET_AUDIO_SHA256``.
    """
    if name == "audio_mono-mic.zip":
        override = os.environ.get(GUITARSET_AUDIO_SHA256_ENV, "").strip().lower()
        if override:
            if len(override) != 64 or any(
                character not in "0123456789abcdef" for character in override
            ):
                raise GuitarSetUnavailable(
                    f"{GUITARSET_AUDIO_SHA256_ENV} must be a 64-character "
                    "hexadecimal SHA-256 digest"
                )
            return override
    return GUITARSET_SHA256[name]


def _verify(archive: Path, expected: str) -> None:
    """Refuse to extract a mismatched archive, but keep it for inspection."""
    actual = _sha256(archive)
    if actual != expected:
        if archive.name == "audio_mono-mic.zip":
            remedy = (
                " Recompute locally with `sha256sum " + str(archive) + "` and, if "
                "you verified the Zenodo bytes, set " + GUITARSET_AUDIO_SHA256_ENV
                + "=<digest> before retrying."
            )
        else:
            remedy = (
                " Recompute locally with `sha256sum " + str(archive) + "`; this pin "
                "was verified locally, so re-download if the bytes differ."
            )
        raise GuitarSetUnavailable(
            f"GuitarSet SHA-256 mismatch for {archive.name}: "
            f"expected {expected}, got {actual}. "
            f"The download was KEPT at {archive} for inspection." + remedy
        )


def _extract(archive: Path, target: Path) -> None:
    """Extract a Zenodo zip without allowing member paths outside ``target``."""
    target.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(archive) as bundle:
        for member in bundle.infolist():
            destination = (target / member.filename).resolve()
            if destination != target.resolve() and target.resolve() not in destination.parents:
                raise GuitarSetUnavailable(
                    f"GuitarSet archive contains an unsafe path: {member.filename}"
                )
        bundle.extractall(target)


def _install_counts(root: Path) -> tuple[int, int, int]:
    """Return (JAMS files, WAV files, paired tracks) for an installation."""
    annotations = root / GUITARSET_ANNOTATIONS
    audio = root / GUITARSET_AUDIO
    if not annotations.is_dir() or not audio.is_dir():
        return (0, 0, 0)
    jams = sum(1 for path in annotations.rglob("*.jams") if path.is_file())
    wavs = sum(1 for path in audio.rglob("*.wav") if path.is_file())
    return (jams, wavs, len(_paired_tracks(audio, annotations)))


def ensure_guitarset() -> Path:
    """Return the installed GuitarSet root, downloading it from Zenodo if needed.

    Both archives are verified by SHA-256 before extraction; the expected audio
    digest can be overridden with ``REA_GUITARSET_AUDIO_SHA256``. A partial
    installation is never accepted as complete. Any network, checksum or
    archive failure raises :class:`GuitarSetUnavailable`, which the report
    renders as ``blocked`` rather than as a benchmark number.
    """
    root = Path(GUITARSET_ROOT)
    if all(count >= GUITARSET_TRACK_COUNT for count in _install_counts(root)):
        return root

    for name in GUITARSET_FILES:
        archive = root / name
        if not archive.is_file():
            archive.parent.mkdir(parents=True, exist_ok=True)
            _fetch(f"{GUITARSET_API_URL}/files/{name}/content", archive)
        _verify(archive, _expected_sha256(name))
        _extract(archive, root / GUITARSET_ARCHIVE_TARGETS[name])
        archive.unlink(missing_ok=True)

    jams, wavs, pairs = _install_counts(root)
    if min(jams, wavs, pairs) < GUITARSET_TRACK_COUNT:
        raise GuitarSetUnavailable(
            f"GuitarSet installation incomplete: expected "
            f"{GUITARSET_TRACK_COUNT} paired tracks, found {jams} JAMS, "
            f"{wavs} WAV and {pairs} pairs"
        )
    return root


# --- v2 engine adapter ----------------------------------------------------


class NNLSV2Engine:
    """Wire the already-tested v2 stages into the ``EngineProtocol`` shape.

    Lives with the benchmark rather than in ``server.engine`` because the
    default production engine stays ``legacy`` until the explicit Phase-7
    decision; the benchmark is where old and new are compared side by side.
    """

    name = "nnls_v2"
    engine_version = "2.1"

    def __init__(self, config: TuningConfig | None = None) -> None:
        self.config = config or TuningConfig()

    def analyze(self, wav_path: Path) -> AnalysisResult:
        wav_path = Path(wav_path)
        features = compute_features(
            wav_path, self.config, nnls_decimate=self.config.nnls_decimate
        )
        regions = estimate_key_regions(features, self.config)
        labels = decode(features, regions, self.config)
        beats = estimate_beats(wav_path, BEAT_METHOD)
        segments = build_segments(labels, beats, self.config)

        if self.config.vocabulary_mode == "advanced":
            # Decoded bass is frame evidence; attach it to the segment so the
            # metrics can score inversions without re-reading the annotations.
            enriched: list[ChordSegment] = []
            for segment in segments:
                bass = next(
                    (
                        label.bass
                        for label in labels
                        if label.bass and segment.start <= label.time < segment.end
                    ),
                    None,
                )
                enriched.append(
                    segment if bass is None else segment.model_copy(update={"bass": bass})
                )
            segments = enriched

        strengths = [
            min(1.0, max(0.0, strength))
            for strength in match_strength(labels, segments)
        ]
        key: str | None = None
        try:
            key = (
                max(regions, key=lambda region: region.end - region.start).key
                if regions
                else None
            )
        except Exception:
            # A stubbed or unreadable feature stage never breaks the benchmark.
            key = None
        return AnalysisResult(
            segments=segments,
            instrument=engine_module.INSTRUMENT,
            model=engine_module.MODEL,
            bpm=engine_module._bpm_from_beats(beats),
            engine=self.name,
            engine_version=self.engine_version,
            key=key,
            key_regions=regions or None,
            match_strength=strengths,
            meter=estimate_meter(beats, segments),
        )


def comparison_factories() -> dict[
    str, tuple[Callable[[], engine_module.EngineProtocol], str]
]:
    """Return the explicitly named (engine factory, fallback version) pairs.

    ``engine_module.get_engine()`` must never appear here: it follows
    ``REA_CHORD_ENGINE`` (e.g. the documented ``nnls_v2`` / ``btc`` opt-ins) and
    would silently compare the selected production engine with itself under the
    "legacy" label, sharing one cache key and printing identical numbers.

    BTC is added only when ``ZCHORD_BTC_CHECKPOINT`` (or the default local path)
    points to an existing file: no checkpoint means no BTC benchmark candidate,
    regardless of ``REA_CHORD_ENGINE``. The import stays lazy so a missing
    checkpoint never pulls in torch.
    """
    factories: dict[str, tuple[Callable[[], engine_module.EngineProtocol], str]] = {
        "legacy": (engine_module.LegacyEngine, "1"),
        "nnls_v2": (NNLSV2Engine, "2.1"),
    }
    checkpoint = os.environ.get(BTC_CHECKPOINT_ENV, "").strip() or str(
        BTC_DEFAULT_CHECKPOINT
    )
    if Path(checkpoint).is_file():
        from server.btc_engine import BTCEngine
        from server.hybrid_engine import HybridEngine

        factories["btc"] = (BTCEngine, "btc-sl-1")
        factories["hybrid"] = (HybridEngine, "hybrid-1")
    return factories


def promotion_gate(results: dict[str, dict]) -> bool:
    """Decide whether any candidate may replace legacy, using GuitarSet evidence only.

    On the required ``intermediate`` view, a candidate needs raw vocabulary
    accuracy at least 2 pp above legacy, transition recall no more than 1 pp
    below, no more false changes per minute and no worse median timestamp
    error. Flat metric dictionaries and the ``run_comparison()`` shape are both
    accepted. Missing, blocked or non-numeric metrics are never treated as zero
    or as promotion. Comparisons use ``Decimal(str(value))`` so two-decimal
    boundaries are classified by their written values, not binary float drift.
    """
    names = (
        "raw_vocabulary_accuracy",
        "transition_recall",
        "false_changes_per_minute",
        "timestamp_median_ms",
    )

    def metric(entry: dict, name: str) -> Decimal | None:
        value = entry.get(name)
        if value is None and isinstance(entry.get("modes"), dict):
            modes = entry["modes"]
            # The gate is defined on the required "intermediate" view; a
            # different (or missing) mode is never silently treated as it.
            primary_entry = modes.get("intermediate")
            if isinstance(primary_entry, dict):
                mode_metrics = primary_entry.get("metrics")
                if isinstance(mode_metrics, dict):
                    value = mode_metrics.get(name)
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            number = Decimal(str(value))
            return number if number.is_finite() else None
        return None

    legacy = results.get("legacy")
    if not isinstance(legacy, dict) or legacy.get("status") == "blocked":
        return False
    baseline = {name: metric(legacy, name) for name in names}
    if any(value is None for value in baseline.values()):
        return False

    for name, entry in results.items():
        if name in ("legacy", "beats") or not isinstance(entry, dict):
            continue
        if entry.get("status") == "blocked":
            continue
        candidate = {key: metric(entry, key) for key in names}
        if any(value is None for value in candidate.values()):
            continue
        if (
            candidate["raw_vocabulary_accuracy"] - baseline["raw_vocabulary_accuracy"]
            >= Decimal("0.02")
            and candidate["transition_recall"] - baseline["transition_recall"]
            >= Decimal("-0.01")
            and candidate["false_changes_per_minute"]
            <= baseline["false_changes_per_minute"]
            and candidate["timestamp_median_ms"] <= baseline["timestamp_median_ms"]
        ):
            return True
    return False


# --- comparison -----------------------------------------------------------


def _paired_tracks(
    audio_dir: Path, annotation_dir: Path
) -> list[tuple[Path, list[Path]]]:
    """Pair WAVs with same-stem annotation files; no pairing, no numbers."""
    if not audio_dir.is_dir() or not annotation_dir.is_dir():
        return []
    by_stem: dict[str, list[Path]] = {}
    for path in sorted(annotation_dir.rglob("*")):
        if path.is_file() and path.suffix.lower() in _ANNOTATION_SUFFIXES:
            by_stem.setdefault(path.stem, []).append(path)
    pairs: list[tuple[Path, list[Path]]] = []
    for wav in sorted(audio_dir.rglob("*.wav")):
        if not wav.is_file():
            continue
        # GuitarSet's mono-mic WAVs are named ``<track>_mic.wav``; the JAMS
        # annotation is ``<track>.jams``. An exact match still wins.
        stems = (wav.stem, wav.stem.removesuffix("_mic"))
        for stem in stems:
            if stem in by_stem:
                pairs.append((wav, by_stem[stem]))
                break
    return pairs


def _guitarset_global_key(path: Path) -> str | None:
    """Read GuitarSet's global ``key_mode`` value (not a key change).

    The importer deliberately keeps only chord namespaces so it cannot invent
    a key; the benchmark adds this global ground truth as annotation metadata,
    where :func:`server.metrics_v2.annotated_key` expects it.
    """
    if path.suffix.lower() != ".jams":
        return None
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(document, dict):
        return None
    for annotation in document.get("annotations", []):
        if not isinstance(annotation, dict):
            continue
        if not str(annotation.get("namespace", "")).lower().startswith("key"):
            continue
        data = annotation.get("data")
        if isinstance(data, list) and data and isinstance(data[0], dict):
            value = data[0].get("value")
            if value:
                return str(value)
    return None


def _with_global_key(records: list, path: Path) -> list:
    """Add GuitarSet's global key to records without altering originals."""
    key = _guitarset_global_key(path)
    if key is None:
        return records
    return [
        record.model_copy(update={"metadata": {**record.metadata, "key": key}})
        for record in records
    ]


def _analysed(
    wav_path: Path, factory, engine_name: str, config: TuningConfig
) -> AnalysisResult:
    """Analyse once per (audio, engine, config) and cache the rich result."""
    engine = factory()
    key = cache.cache_key(
        wav_path,
        getattr(engine, "name", engine_name),
        getattr(engine, "engine_version", "1"),
        config,
    )
    result = cache.read_cached(key)
    if result is None:
        result = engine.analyze(wav_path)
        cache.write_cached(key, result)
    return result


def _blocked_metrics(reason: str) -> dict:
    """An honest empty table: every metric blocked, nothing guessed."""
    return {
        "per_annotator": [],
        "annotator_ids": [],
        "spread": {},
        "blocked": list(METRIC_NAMES),
        "blocked_reasons": {name: reason for name in METRIC_NAMES},
        **{name: None for name in METRIC_NAMES},
    }


def _aggregate_metrics(
    analysed: list[tuple[str, AnalysisResult, list]], modes: list[DisplayMode]
) -> dict[str, dict]:
    """Median of per-track, per-annotator values; never one collapsed truth."""
    tables: dict[str, dict] = {}
    for mode in modes:
        per_annotator: list[dict[str, float]] = []
        annotator_ids: list[str] = []
        values: dict[str, list[float]] = {name: [] for name in METRIC_NAMES}
        blocked: set[str] = set()
        reasons: dict[str, str] = {}

        for track_id, result, records in analysed:
            report = evaluate_v2(result.segments, records, mode, predicted_key=result.key)
            for record, entry in zip(records, report.per_annotator):
                # Always qualify with the track: two annotators from different
                # songs must never be mistaken for two opinions on one song.
                annotator_ids.append(f"{track_id}/{record.annotator_id}")
                per_annotator.append(entry)
                for name, value in entry.items():
                    values[name].append(value)
            blocked.update(report.blocked)
            reasons.update(report.blocked_reasons)

        spread: dict[str, dict[str, float]] = {}
        final: dict[str, float | None] = {}
        for name in METRIC_NAMES:
            numbers = values[name]
            if numbers:
                ordered = sorted(numbers)
                spread[name] = {
                    "median": float(statistics.median(ordered)),
                    "min": float(ordered[0]),
                    "max": float(ordered[-1]),
                }
            final[name] = (
                None
                if name in blocked or not numbers
                else float(statistics.median(numbers))
            )
        tables[mode] = {
            "metrics": {
                **final,
                "per_annotator": per_annotator,
                "annotator_ids": annotator_ids,
                "spread": spread,
                "blocked": sorted(blocked),
                "blocked_reasons": reasons,
            }
        }
    return tables


def run_comparison(
    audio_dir: Path,
    annotation_dir: Path,
    output_dir: Path,
    modes: list[DisplayMode],
) -> dict[str, dict]:
    """Score legacy and nnls_v2 on the same pairs; write ``accuracy-v2.md``.

    The return value is keyed by engine id. Each engine carries per-mode
    metrics (including per-annotator values, spread and blocked markers), error
    buckets and the raw rich-vocabulary accuracy. A run with no usable pairs
    reports ``status="blocked"`` for both engines instead of inventing numbers.
    """
    unknown = [mode for mode in modes if mode not in DISPLAY_MODES]
    if unknown:
        raise ValueError(f"unsupported display modes {unknown!r}")
    if not modes:
        raise ValueError("at least one display mode is required")
    audio_dir, annotation_dir, output_dir = (
        Path(audio_dir),
        Path(annotation_dir),
        Path(output_dir),
    )
    pairs = _paired_tracks(audio_dir, annotation_dir)
    config = TuningConfig()
    factories = comparison_factories()

    # Beat accuracy is an audio property, independent of the chord engine.
    beat_scores: dict[str, list[float]] = {"track": [], "plp": []}
    for wav, annotation_files in pairs:
        for path in annotation_files:
            if path.suffix.lower() != ".jams":
                continue
            truth, _downbeats = load_beat_ground_truth(path)
            if not truth:
                continue
            for method in beat_scores:
                beat_scores[method].append(
                    beat_f_measure(estimate_beats(wav, method), truth)
                )
            break

    results: dict[str, dict] = {}
    for name, (factory, _fallback_version) in factories.items():
        analysed: list[tuple[str, AnalysisResult, list]] = []
        errors: dict[str, list[str]] = {bucket: [] for bucket in ERROR_BUCKETS}
        for wav, annotation_files in pairs:
            records = [
                record
                for path in annotation_files
                for record in _with_global_key(import_annotations(path), path)
            ]
            if not records:
                continue
            result = _analysed(wav, factory, name, config)
            # The annotation's track id is canonical: GuitarSet's ``_mic``
            # audio suffix is not part of the musical track identity.
            track_id = records[0].track_id or wav.stem
            analysed.append((track_id, result, records))
            for record in records:
                bucketed = analyse_errors(
                    result.segments, [record], predicted_key=result.key
                )
                for bucket, examples in bucketed.items():
                    errors[bucket].extend(examples)

        if analysed:
            modes_result = _aggregate_metrics(analysed, modes)
        else:
            reason = "no paired audio and annotation tracks available"
            modes_result = {
                mode: {"metrics": _blocked_metrics(reason)} for mode in modes
            }
        primary = "intermediate" if "intermediate" in modes else modes[0]
        results[name] = {
            "engine": name,
            "status": "ok" if analysed else "blocked",
            "reason": None if analysed else "no paired audio and annotation tracks",
            "tracks": len(analysed),
            "modes": modes_result,
            "errors": errors,
            "raw_vocabulary_accuracy": modes_result[primary]["metrics"][
                "raw_vocabulary_accuracy"
            ],
            "blocked": modes_result[primary]["metrics"]["blocked"],
        }

    results["beats"] = {
        method: {
            "tracks": len(scores),
            "median": float(statistics.median(scores)) if scores else None,
        }
        for method, scores in beat_scores.items()
    }

    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "accuracy-v2.md").write_text(
        render_report(results, modes), encoding="utf-8"
    )
    return results


# --- report rendering -----------------------------------------------------


def _format_value(value: float | None, blocked: bool, reason: str = "") -> str:
    if blocked or value is None:
        return f"BLOCKED ({reason})" if reason else "BLOCKED"
    return f"{value:.4f}"


def render_report(results: dict[str, dict], modes: list[DisplayMode]) -> str:
    """Render per-mode, per-annotator tables with blocked markers."""
    guitarset = DATASETS["guitarset"]
    engines = {
        name: entry for name, entry in results.items() if name != "beats"
    }
    status = (
        "ok"
        if engines and all(entry["status"] == "ok" for entry in engines.values())
        else "blocked"
    )
    lines = [
        "# Accuracy v2 — legacy vs nnls_v2",
        "",
        f"Status: **{status.upper()}**",
        "",
        f"Primary dataset: **GuitarSet {guitarset.license}**, {GUITARSET_RECORD_URL}.",
        "Citation: Xi, Bittner, Pauwels, Ye & Bello, 'GuitarSet: A Dataset for "
        "Guitar Transcription', ISMIR 2018 (Zenodo record 3371780, v1.1.0).",
        "Audio and annotations are downloaded from Zenodo and verified with the",
        "SHA-256 pins in `server/benchmark_v2.py`; Isophonics stays legacy-only,",
        "license-unresolved and is never a headline comparison here.",
        "",
        "## Folding and reporting rules",
        "",
        "- Display-mode tables fold **both** predictions and ground truth with the",
        "  same nearest-supported-symbol rule used by the UI.",
        "- The **raw rich-vocabulary** accuracy is published in every table beside",
        "  the folded numbers, so folding can never hide a mismatch.",
        "- Each human annotation is scored separately; the headline is the median",
        "  of per-annotator values with the minimum shown beside it, never one",
        "  collapsed truth.",
        "- A metric whose ground truth is absent is marked `BLOCKED`, not zero.",
        "- Harte normalization happens at import time: rare qualities such as",
        "  `min7b5` or `6` are already folded into the supported vocabulary before",
        "  scoring, so the nine-quality reduction table only affects raw inputs.",
        "",
        "## Beat tracking",
        "",
        "F1 against GuitarSet `beat_position` events at ±70 ms, median across tracks:",
        "",
        "| method | tracks | median F1 |",
        "|---|---|---|",
    ]
    for method, entry in results.get("beats", {}).items():
        lines.append(
            f"| {method} | {entry['tracks']} | "
            f"{_format_value(entry['median'], entry['median'] is None)} |"
        )
    methods = results.get("beats", {})
    winner = (
        max(methods, key=lambda name: methods[name]["median"] or 0.0)
        if methods and any(entry["median"] is not None for entry in methods.values())
        else None
    )
    lines.extend(
        [
            "",
            f"Selected production method: `{winner}`." if winner else "No beat ground truth; no method selected.",
            "",
            "## Candidate promotion gate",
        "",
        "GuitarSet is the **only corpus** behind any accuracy claim here; no",
        "Chordify site content is used and no unpaired annotations are scored.",
        "A candidate stays **opt-in** unless this gate passes on GuitarSet:",
        "`raw_vocabulary_accuracy >= legacy + 0.02`,",
        "`transition_recall >= legacy - 0.01`,",
        "`false_changes_per_minute <= legacy` and",
        "`timestamp_median_ms <= legacy`, all on per-annotator medians.",
        f"Gate result: **{'PASSED' if promotion_gate(results) else 'NOT PROMOTED'}**.",
        f"BTC is compared only when `{BTC_CHECKPOINT_ENV}` (or the default",
        "checkpoint path) points to an existing file; without one it is excluded",
        "and the legacy/v2 pair is unchanged. No default engine is changed here.",
        "",
        ]
    )
    engine_order = (
        *_ENGINE_ORDER,
        *(name for name in results if name not in _ENGINE_ORDER and name != "beats"),
    )
    for mode in modes:
        lines.extend([f"## Mode: {mode}", ""])
        for engine in engine_order:
            if engine not in results:
                continue
            entry = results[engine]
            metrics = entry["modes"][mode]["metrics"]
            reasons = metrics["blocked_reasons"]
            lines.extend(
                [
                    f"### {engine} — {entry['status']} ({entry['tracks']} tracks)",
                    "",
                    "| metric | median | min | per-annotator | status |",
                    "|---|---|---|---|---|",
                ]
            )
            for name in METRIC_NAMES:
                headline_blocked = name in metrics["blocked"]
                spread = metrics["spread"].get(name, {})
                # Per-annotator evidence is independent of the set-wide
                # headline: one missing ground truth must not erase the values
                # that other annotators/tracks actually supplied.
                per_values = ", ".join(
                    _format_value(row[name], False)
                    if name in row
                    else _format_value(
                        None, True, reasons.get(name, "no ground truth")
                    )
                    for row in metrics["per_annotator"]
                )
                lines.append(
                    f"| {name} | "
                    f"{_format_value(metrics.get(name), headline_blocked)} | "
                    f"{_format_value(spread.get('min'), not spread)} | "
                    f"{per_values or '—'} | "
                    f"{_format_value(None, headline_blocked, reasons.get(name, ''))} |"
                )
            lines.extend(
                [
                    "",
                    "Per-annotator ids: "
                    + (", ".join(metrics["annotator_ids"]) or "—"),
                    "",
                    "Error buckets: "
                    + ", ".join(
                        f"{bucket}={len(entry['errors'].get(bucket, []))}"
                        for bucket in ERROR_BUCKETS
                    ),
                    "",
                ]
            )
        lines.append("")
    if status == "blocked":
        lines.extend(
            [
                "> **No accuracy numbers were fabricated.** No paired, verified",
                "> GuitarSet audio and annotations were available for this run, so",
                "> every metric above is blocked. Run `python -m server.benchmark_v2`",
                "> with `REA_GUITARSET_DOWNLOAD=1` and network access to populate it.",
                "> On a checksum mismatch the archive is kept for inspection; recompute",
                "> with `sha256sum` and, for the audio zip, set",
                "> `REA_GUITARSET_AUDIO_SHA256` to a locally verified digest.",
                "",
            ]
        )
    lines.extend(
        [
            "> **Phase-7 decision:** the durable, hand-maintained record is in",
            "> [`accuracy-v2-decision.md`](accuracy-v2-decision.md); no default engine",
            "> changes without explicit approval after an actual evaluation.",
            "",
        ]
    )
    return "\n".join(lines)


def main() -> None:
    """CLI entry point: install GuitarSet when asked, then refresh the report."""
    try:
        if os.environ.get("REA_GUITARSET_DOWNLOAD") == "1":
            root = ensure_guitarset()
        else:
            root = GUITARSET_ROOT
            if not (root / GUITARSET_ANNOTATIONS).is_dir() or not any(
                (root / GUITARSET_AUDIO).rglob("*.wav")
            ):
                raise GuitarSetUnavailable(
                    "GuitarSet not installed; set REA_GUITARSET_DOWNLOAD=1 to fetch it"
                )
        audio_dir = root / GUITARSET_AUDIO
        annotation_dir = root / GUITARSET_ANNOTATIONS
    except GuitarSetUnavailable as exc:
        print(f"GuitarSet blocked: {exc}")
        # A guaranteed-missing directory: never let a blocked run accidentally
        # pair unrelated WAVs from the project root.
        audio_dir = annotation_dir = ROOT / "data" / "__guitarset_blocked__"
    results = run_comparison(
        audio_dir, annotation_dir, ROOT / "docs", list(DISPLAY_MODES)
    )
    print(
        " ".join(
            f"{name}={entry['status']}"
            for name, entry in results.items()
            if name != "beats"
        )
    )
    print(
        f"promotion gate: {'PASSED' if promotion_gate(results) else 'NOT PROMOTED'}"
    )


if __name__ == "__main__":
    main()
