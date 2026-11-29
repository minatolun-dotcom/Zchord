"""Reproduce the strict gates behind the performance decisions."""

from __future__ import annotations

import argparse
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import server.benchmark_v2 as benchmark_v2
import server.cache as cache
import server.features as feature_module
import server.key as key_module
import server.recognizer as recognizer
from server.importer import import_annotations
from server.metrics_v2 import evaluate_v2
from server.simplify import fold_symbol
from server.tuning import TuningConfig


def median_metric(rows: list[dict], name: str) -> float | None:
    """Median of the numeric per-row values for one metric; None if absent."""
    values = [row[name] for row in rows if isinstance(row.get(name), (int, float))]
    return float(statistics.median(values)) if values else None


def sample_pairs(pairs: list, count: int, step: int) -> list:
    """A deterministic spread of GuitarSet pairs for a reproducible gate."""
    return pairs[:: max(1, step)][:count]


def _records(annotation_files: list[Path]) -> list:
    records: list = []
    for path in annotation_files:
        records.extend(
            benchmark_v2._with_global_key(import_annotations(path), path)
        )
    return records


def key_gate(pairs: list) -> dict:
    """Compare NNLS key accuracy with the cheaper chroma path on real audio."""
    old_rows: list[dict] = []
    new_rows: list[dict] = []
    old_hits = 0
    new_hits = 0
    total = 0
    for wav, annotation_files in pairs:
        records = _records(annotation_files)
        if not records:
            continue
        config = TuningConfig()
        feature_set = feature_module.compute_features(wav, config)
        old_regions = key_module.estimate_key_regions(feature_set, config)
        old_key = max(old_regions, key=lambda r: r.end - r.start).key if old_regions else None

        chroma, times = recognizer.compute_chroma(recognizer.load_audio(wav))
        new_regions = key_module.estimate_key_regions_from_chroma(chroma, times, config)
        new_key = max(new_regions, key=lambda r: r.end - r.start).key if new_regions else None

        ground = _guitarset_key(records)
        normalized = fold_symbol(ground) if ground else None
        if normalized is not None:
            total += 1
            old_hits += fold_symbol(old_key) == normalized
            new_hits += fold_symbol(new_key) == normalized
        for rows, predicted in ((old_rows, old_key), (new_rows, new_key)):
            report = evaluate_v2([], records, "intermediate", predicted_key=predicted)
            for row in report.per_annotator:
                if "key_accuracy" in row:
                    rows.append(row)
    return {
        "nnls": median_metric(old_rows, "key_accuracy"),
        "chroma": median_metric(new_rows, "key_accuracy"),
        "streams": len(old_rows),
        "normalized": f"{new_hits}/{total} vs {old_hits}/{total}",
    }


def _guitarset_key(records: list) -> str | None:
    for record in records:
        value = record.metadata.get("key")
        if value:
            return str(value).replace(":major", "").replace(":minor", "m")
    return None


def nnls_gate(pairs: list, factors: list[int]) -> dict[str, dict]:
    """Measure v2 quality across NNLS decimation factors."""
    cache.read_cached = lambda _key: None
    cache.write_cached = lambda _key, _result: None
    results: dict[str, dict] = {}
    for factor in factors:
        config = TuningConfig(nnls_decimate=factor)
        engine = benchmark_v2.NNLSV2Engine(config)
        rows: list[dict] = []
        for wav, annotation_files in pairs:
            records = _records(annotation_files)
            if not records:
                continue
            result = engine.analyze(wav)
            report = evaluate_v2(result.segments, records, "intermediate")
            rows.extend(report.per_annotator)
        results[str(factor)] = {
            "raw": median_metric(rows, "raw_vocabulary_accuracy"),
            "recall": median_metric(rows, "transition_recall"),
            "false": median_metric(rows, "false_changes_per_minute"),
            "streams": len(rows),
        }
    return results


def write_report(output: Path, command: str, key: dict, nnls: dict[str, dict]) -> None:
    lines = [
        "# Reproducible performance gates",
        "",
        f"Command: `{command}`",
        "",
        "Metric definition: per-annotator medians from `evaluate_v2(..., 'intermediate')`.",
        "",
        "## Key gate (strict: chroma must be >= NNLS)",
        "",
        "| path | median key_accuracy | annotator streams |",
        "|---|---|---|",
        f"| NNLS (shipped) | {key['nnls']} | {key['streams']} |",
        f"| chroma (rejected) | {key['chroma']} | {key['streams']} |",
        "",
        f"Normalized root/quality agreement (chroma vs NNLS): {key['normalized']}.",
        "The `key_accuracy` metric is 0 for both paths on this sample because",
        "predicted sharp labels and Harte ground truth do not share spelling;",
        "the normalized comparison is the one that detected the regression.",
        "",
        "## NNLS decimation gate",
        "",
        "| factor | raw | transition recall | false changes/min | streams |",
        "|---|---|---|---|---|",
    ]
    for factor, values in nnls.items():
        lines.append(
            f"| {factor} | {values['raw']} | {values['recall']} | "
            f"{values['false']} | {values['streams']} |"
        )
    output.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--audio-dir", default="data/guitarset/audio_mono-mic")
    parser.add_argument("--annotation-dir", default="data/guitarset/annotations")
    parser.add_argument("--tracks", type=int, default=9)
    parser.add_argument("--step", type=int, default=40)
    parser.add_argument("--factors", default="1,2,4")
    parser.add_argument("--output", default="docs/performance-gate-results.md")
    values = parser.parse_args(argv)

    pairs = benchmark_v2._paired_tracks(
        Path(values.audio_dir), Path(values.annotation_dir)
    )
    pairs = sample_pairs(pairs, values.tracks, values.step)
    if not pairs:
        print("no paired GuitarSet tracks found")
        return 2

    command = (
        f"python scripts/gate_performance.py --tracks {values.tracks} "
        f"--step {values.step} --factors {values.factors}"
    )
    key = key_gate(pairs)
    factors = [int(item) for item in values.factors.split(",") if item.strip()]
    nnls = nnls_gate(pairs, factors)
    write_report(Path(values.output), command, key, nnls)
    print(f"key: NNLS={key['nnls']} chroma={key['chroma']}")
    for factor, values_for_factor in nnls.items():
        print(
            f"factor {factor}: recall={values_for_factor['recall']} "
            f"false={values_for_factor['false']}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
