"""Build and write the three curated packs."""
from __future__ import annotations

import argparse
import sys
import time

from tactics.build import build_all, build_part1_only, load_sample
from tactics.config import BUILD_SEED, SAMPLE_PATH, SOURCE_PATH
from tactics.packs import sha256_file, write_packs, write_part1_pack


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--seed", type=int, default=BUILD_SEED)
    ap.add_argument(
        "--part1-only",
        action="store_true",
        help="Rebuild only Thematic Practice, keeping all Phase 3 packs untouched.",
    )
    args = ap.parse_args()

    if not SAMPLE_PATH.exists():
        print(f"Missing sample: {SAMPLE_PATH}", file=sys.stderr)
        print("Run: python -m scripts.sample_hf", file=sys.stderr)
        return 1

    start = time.time()
    print("Loading sample…")
    puzzles, bad = load_sample(SAMPLE_PATH)
    print(f"Parsed {len(puzzles):,} valid puzzles ({bad:,} skipped)")

    source_sha = sha256_file(SOURCE_PATH) if SOURCE_PATH.exists() else None
    sample_sha = sha256_file(SAMPLE_PATH)

    metadata = dict(seed=args.seed, source_sha=source_sha, sample_sha=sample_sha)
    if args.part1_only:
        print("Selecting Thematic Practice and preserving Phase 3…")
        part1, _, report = build_part1_only(puzzles)
        manifest = write_part1_pack(part1, report, **metadata)
    else:
        print("Selecting Thematic Practice, Mixed Ladder and Final Practice Test…")
        result = build_all(puzzles, args.seed)
        manifest = write_packs(result, **metadata)

    print(f"Packs: {manifest['packs']}")
    print(f"Done in {time.time() - start:.1f}s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
