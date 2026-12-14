"""Process the raw datasets once and cache the results.

Usage (from the project folder):
    python -m scripts.preprocess
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.data_loader import DatasetError  # noqa: E402
from src.pipeline import run_pipeline  # noqa: E402

if __name__ == "__main__":
    try:
        meta = run_pipeline()
    except DatasetError as exc:
        print(f"\nERROR: {exc}")
        sys.exit(1)
    g = meta["graph_stats"]
    print(f"\nUnique directed edges: {g['unique_directed_edges']:,}")
