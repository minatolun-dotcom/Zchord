from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data" / "songs"
BENCHMARK_DIR = ROOT / "data" / "benchmark"

MAX_UPLOAD_BYTES = 50 * 1024 * 1024
MAX_DURATION_SECONDS = 900
ALLOWED_HOSTS = {"youtube.com", "www.youtube.com", "youtu.be", "m.youtube.com"}
