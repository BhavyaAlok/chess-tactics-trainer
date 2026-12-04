"""Build the Pre-alignment pack (10 rated sets × 6 normal-distributed puzzles)."""
from __future__ import annotations

from tactics.prealignment import build_prealignment_pack


def main() -> None:
    report = build_prealignment_pack()
    print(
        f"Pre-alignment built: {report['count']} puzzles in {report['sets']} sets "
        f"({report['min_rating']}–{report['max_rating']}, mean {report['mean_rating']}); "
        f"{report['tracks']} tracks and {report['subthemes']} subtags covered."
    )


if __name__ == "__main__":
    main()
