"""Gate the batched NNLS solver against the exact SciPy path on GuitarSet."""

from __future__ import annotations

import argparse
import math
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import server.benchmark_v2 as benchmark_v2
import server.cache as cache
import server.features as feature_module
from scripts.gate_performance import _records, sample_pairs
from server.metrics_v2 import evaluate_v2
from server.simplify import fold_symbol
from server.tuning import TuningConfig

METRICS = (
    "raw_vocabulary_accuracy",
    "transition_recall",
    "false_changes_per_minute",
    "key_accuracy",
)


def median_of(rows: list[dict], name: str) -> float | None:
    values = [
        row[name]
        for row in rows
        if isinstance(row.get(name), (int, float))
        and math.isfinite(float(row[name]))
    ]
    return float(statistics.median(values)) if values else None


def _analyze(wav: Path, solver: str, factor: int):
    config = TuningConfig(nnls_decimate=factor)
    original = benchmark_v2.compute_features
    benchmark_v2.compute_features = lambda path, cfg, **kwargs: feature_module.compute_features(
        path, cfg, solver=solver, **kwargs
    )
    try:
        engine = benchmark_v2.NNLSV2Engine(config)
        return engine.analyze(wav)
    finally:
        benchmark_v2.compute_features = original


def _evaluate(result, records: list):
    return evaluate_v2(
        result.segments,
        records,
        "intermediate",
        predicted_key=getattr(result, "key", None),
    )


def solver_metrics(pairs: list, factor: int = 1) -> dict[str, dict]:
    original_read, original_write = cache.read_cached, cache.write_cached
    cache.read_cached = lambda _key: None
    cache.write_cached = lambda _key, _result: None
    results: dict[str, dict] = {}
    try:
        for solver in ("scipy", "batched"):
            rows: list[dict] = []
            hits = total = 0
            started = time.perf_counter()
            for wav, annotation_files in pairs:
                records = _records(annotation_files)
                if not records:
                    continue
                result = _analyze(Path(wav), solver, factor)
                rows.extend(_evaluate(result, records).per_annotator)
                truth = records[0].metadata.get("key")
                if truth:
                    folded = fold_symbol(
                        str(truth).replace(":major", "").replace(":minor", "m")
                    )
                    predicted = fold_symbol(getattr(result, "key", None))
                    if folded is not None and predicted is not None:
                        total += 1
                        hits += int(folded == predicted)
            results[solver] = {
                "seconds": time.perf_counter() - started,
                "raw": median_of(rows, "raw_vocabulary_accuracy"),
                "recall": median_of(rows, "transition_recall"),
                "false": median_of(rows, "false_changes_per_minute"),
                "key": median_of(rows, "key_accuracy"),
                "normalized_key": hits / total if total else None,
            }
    finally:
        cache.read_cached, cache.write_cached = original_read, original_write
    return results


def passes_gate(results: dict[str, dict]) -> bool:
    exact, batched = results.get("scipy"), results.get("batched")
    if not exact or not batched:
        return False
    for name, higher_is_better in (
        ("raw", True),
        ("recall", True),
        ("key", True),
        ("normalized_key", True),
        ("false", False),
    ):
        left, right = exact.get(name), batched.get(name)
        if left is None or right is None:
            return False
        if not math.isfinite(float(left)) or not math.isfinite(float(right)):
            return False
        if higher_is_better and right < left:
            return False
        if not higher_is_better and right > left:
            return False
    return True


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--audio-dir", default="data/guitarset/audio_mono-mic")
    parser.add_argument("--annotation-dir", default="data/guitarset/annotations")
    parser.add_argument("--tracks", type=int, default=9)
    parser.add_argument("--step", type=int, default=40)
    parser.add_argument("--factor", type=int, default=2)
    parser.add_argument("--output", default="docs/nnls-solver-gate.md")
    values = parser.parse_args(argv)
    pairs = sample_pairs(
        benchmark_v2._paired_tracks(
            Path(values.audio_dir), Path(values.annotation_dir)
        ),
        values.tracks,
        values.step,
    )
    if not pairs:
        print("no paired GuitarSet tracks found")
        return 2
    results = solver_metrics(pairs, values.factor)
    verdict = "PASS" if passes_gate(results) else "FAIL"
    print(f"gate: {verdict}")
    for solver, metrics in results.items():
        print(f"{solver}: {metrics}")
    lines = [
        "# Batched NNLS solver gate",
        "",
        f"Command: `python scripts/nnls_solver_gate.py --tracks {values.tracks} "
        f"--step {values.step} --factor {values.factor}`",
        "",
        f"Verdict: **{verdict}**",
        "",
        "| solver | seconds | raw | recall | false/min | key | normalized key |",
        "|---|---|---|---|---|---|---|",
    ]
    for solver, metrics in results.items():
        lines.append(
            f"| {solver} | {metrics['seconds']:.2f} | {metrics['raw']} | "
            f"{metrics['recall']} | {metrics['false']} | {metrics['key']} | "
            f"{metrics['normalized_key']} |"
        )
    Path(values.output).write_text("\n".join(lines) + "\n", encoding="utf-8")
    return 0 if verdict == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
