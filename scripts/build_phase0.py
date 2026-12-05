"""Build or refine Phase 1 learning packs (13 chapters, 50 tagged check, 100 untagged test)."""
from __future__ import annotations

import argparse

from tactics.phase0 import build_phase0_packs, refine_learning_sets


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--refine",
        action="store_true",
        help="Keep clean puzzles in 1.2/1.3 and replace only excess endgame/zugzwang slots.",
    )
    args = parser.parse_args()
    if args.refine:
        summary = refine_learning_sets()
        print(
            f"Refined learning sets: tagged replaced={summary['tagged_replaced']} "
            f"(endgames={summary['tagged_endgames']}, zugzwang_quiet={summary['tagged_zug']}); "
            f"mixed replaced={summary['mixed_replaced']} "
            f"(endgames={summary['mixed_endgames']}, zugzwang_quiet={summary['mixed_zug']})."
        )
        return
    report = build_phase0_packs()
    print(
        f"Phase 1 built: {report['learn_chapters']} chapters "
        f"({report['learn_examples']} examples), "
        f"{report['tagged_count']} tagged ({report['tagged_range'][0]}-{report['tagged_range'][1]}), "
        f"{report['mixed_count']} mixed ({report['mixed_range'][0]}-{report['mixed_range'][1]})."
    )


if __name__ == "__main__":
    main()
