"""Nightly review entry point.

usage: python ops/nightly_review.py journal/2026-11-28.jsonl [out_dir]
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agent.review import nightly_review  # noqa: E402

if __name__ == "__main__":
    journal = Path(sys.argv[1])
    out = Path(sys.argv[2]) if len(sys.argv) > 2 else Path("review") / journal.stem
    rep = nightly_review(journal, out)
    print(rep.to_markdown())
    if rep.brier_calibrated >= rep.brier_baseline:
        print("\nWARNING: model is not beating the base rate out of sample. "
              "Do not promote; consider pausing directional trading.")
