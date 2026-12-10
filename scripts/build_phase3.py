"""Build the daily sets and regroup the existing Phase 3.2 and 3.3 packs."""
from __future__ import annotations

from tactics.phase3 import build_all


def main() -> None:
    summary = build_all()
    for key, info in summary.items():
        print(f"{key}: {info['count']} puzzles across {info['sets']} sets")


if __name__ == "__main__":
    main()
