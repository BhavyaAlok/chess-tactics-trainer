"""Build and write the three curated packs."""
from __future__ import annotations

import argparse
import json
import sys
import time

from tactics.build import build_all, build_part1_only, load_sample
from tactics.config import BUILD_SEED, PACK_FILES, SAMPLE_PATH, SOURCE_PATH
from tactics.lichess import normalize_fen
from tactics.packs import sha256_file, write_packs, write_part1_pack


def _reserved_from_existing() -> tuple[set[str], set[str]]:
    ids: set[str] = set()
    fens: set[str] = set()
    for key in ("p2", "p3"):
        path = PACK_FILES[key]
        if not path.exists():
            raise FileNotFoundError(f"Cannot preserve {key}: missing {path}")
        payload = json.loads(path.read_text(encoding="utf-8"))
        for p in payload["puzzles"]:
            ids.add(p["id"])
            fens.add(normalize_fen(p["start_fen"]))
    return ids, fens


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--seed", type=int, default=BUILD_SEED)
    ap.add_argument(
        "--part1-only",
        action="store_true",
        help="Rebuild only Part 1 while keeping Part 2 and Part 3 untouched.",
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

    if args.part1_only:
        reserved_ids, reserved_fens = _reserved_from_existing()
        print("Selecting Part 1 (preserving Parts 2 & 3)…")
        part1, _, p1_report = build_part1_only(
            puzzles,
            reserved_ids=reserved_ids,
            reserved_fens=reserved_fens,
        )
        print("Writing Part 1 pack…")
        manifest = write_part1_pack(
            part1,
            p1_report,
            seed=args.seed,
            source_sha=source_sha,
            sample_sha=sample_sha,
        )
        print(f"\nPart 1: {len(part1)}")
        print(f"Packs: {manifest['packs']}")
        print(f"Done in {time.time() - start:.1f}s")
        return 0

    print("Selecting packs…")
    result = build_all(puzzles, args.seed)

    print("Writing packs…")
    manifest = write_packs(
        result,
        seed=args.seed,
        source_sha=source_sha,
        sample_sha=sample_sha,
    )

    print(f"\nPart 1: {len(result.part1)}")
    print(f"Part 2: {len(result.part2)}")
    print(f"Part 3: {len(result.part3)}")
    print(f"Packs: {manifest['packs']}")
    print(f"Done in {time.time() - start:.1f}s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
