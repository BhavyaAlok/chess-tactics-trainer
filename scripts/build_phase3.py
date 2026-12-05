"""Build Phase 3 packs (3.1 from candidates.db, 3.2/3.3 set-arranged from part2/part3)."""
from __future__ import annotations

from tactics.phase3 import build_all


def main() -> None:
    summary = build_all()
    for key, info in summary.items():
        print(f"{key}: {info['count']} puzzles across {info['sets']} sets")


if __name__ == "__main__":
    main()
