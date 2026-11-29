"""Time chord engines on one real song from a cold cache."""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from server.config import ROOT

DEFAULT_WAV = (
    ROOT / "data" / "songs" / "48d43837b1e1e631a7bec0a9d1d333ca" / "audio.wav"
)
ENGINES = {
    "legacy": "server.engine:LegacyEngine",
    "nnls_v2": "server.benchmark_v2:NNLSV2Engine",
    "learned": "server.learned_engine:LearnedEngine",
}


def time_engine_callable(engine, wav_path: Path) -> dict:
    """Time one engine instance on one WAV; no shared cache."""
    started = time.perf_counter()
    result = engine.analyze(Path(wav_path))
    return {
        "engine": getattr(engine, "name", type(engine).__name__),
        "seconds": time.perf_counter() - started,
        "segments": len(result.segments),
    }


def _engine(name: str):
    module_name, class_name = ENGINES[name].split(":")
    module = __import__(module_name, fromlist=[class_name])
    return getattr(module, class_name)()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wav", type=Path, default=DEFAULT_WAV)
    parser.add_argument("--engines", default=",".join(ENGINES))
    parser.add_argument("--output", type=Path, default=ROOT / "docs" / "performance-results.md")
    values = parser.parse_args(argv)
    if not values.wav.is_file():
        print(f"audio not found: {values.wav}")
        return 2

    import server.cache as cache

    rows: list[dict] = []
    for name in [item.strip() for item in values.engines.split(",") if item.strip()]:
        # A fresh cache directory per engine makes every run cold.
        cache.CACHE_DIR = values.output.parent / f".profile-cache-{name}"
        engine = _engine(name)
        try:
            row = time_engine_callable(engine, values.wav)
        except Exception as exc:  # a missing checkpoint must not fabricate a number
            row = {"engine": name, "seconds": None, "segments": 0, "error": str(exc)}
        rows.append(row)
        print(f"{name}: {row.get('seconds')}s, {row['segments']} segments")

    lines = [
        "# Performance results",
        "",
        f"Workload: `{values.wav}` (cold cache per engine).",
        "",
        "| engine | seconds | segments |",
        "|---|---|---|",
    ]
    for row in rows:
        seconds = row.get("seconds")
        lines.append(
            f"| {row['engine']} | {f'{seconds:.2f}' if seconds is not None else 'BLOCKED'} "
            f"| {row['segments']} |"
        )
    values.output.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
