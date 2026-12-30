#!/usr/bin/env python3
"""Build the Admin Mode replacement pool (default target: 400,000 puzzles).

Admin replacements, Learning, daily sets and Visualize read this pool.
Building the database leaves existing packs unchanged.

    python -m scripts.build_candidates
    python -m scripts.build_candidates --rows 400000 --seed 20261141
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

from tactics.candidate_pool import reserved_from_packs
from tactics.candidate_build import write_candidate_db
from tactics.config import (
    CANDIDATE_SEED,
    CANDIDATE_TARGET,
    CANDIDATES_DB,
    HF_DIR,
    HF_SHARDS,
    PACK_FILES,
)
from tactics.hf_sample import sample_rows
from tactics.lichess import parse_puzzle


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--dir", type=Path, default=HF_DIR)
    ap.add_argument("--out", type=Path, default=CANDIDATES_DB)
    ap.add_argument("--rows", type=int, default=CANDIDATE_TARGET)
    ap.add_argument("--seed", type=int, default=CANDIDATE_SEED)
    ap.add_argument("--batch", type=int, default=50_000)
    ap.add_argument("--valid-ratio", type=float, default=0.85)
    args = ap.parse_args()

    missing = [s for s in HF_SHARDS if not (args.dir / s).exists()]
    if missing:
        print(f"Missing shards in {args.dir}: {', '.join(missing)}", file=sys.stderr)
        print("Run: python -m scripts.download_hf", file=sys.stderr)
        return 1

    pack_ids, pack_fens = reserved_from_packs(PACK_FILES.values(), required=True)
    raw_size = max(args.rows, int(args.rows / max(0.1, args.valid_ratio)))
    print(
        f"Sampling {raw_size:,} raw rows for a {args.rows:,}-puzzle pool "
        f"(excluding {len(pack_ids):,} pack ids)…"
    )

    start = time.time()
    reservoir, rows = sample_rows(args.dir, raw_size, args.seed, args.batch)
    print(f"Parsing {len(reservoir):,} sampled rows…")
    puzzles = []
    invalid = 0
    for row in reservoir:
        p = parse_puzzle(row)
        if p is None:
            invalid += 1
            continue
        puzzles.append(p)

    source_meta = {
        "source": "Lichess/chess-puzzles (Hugging Face Parquet mirror)",
        "source_url": "https://huggingface.co/datasets/Lichess/chess-puzzles",
        "source_license": "CC0",
        "seed": args.seed,
        "rows_scanned": rows,
    }
    print(f"Writing candidate database ({len(puzzles):,} valid, {invalid:,} invalid)…")
    meta = write_candidate_db(
        puzzles,
        args.out,
        exclude_ids=pack_ids,
        exclude_fens=pack_fens,
        source_meta=source_meta,
        target=args.rows,
    )
    print(
        f"Wrote {args.out} ({args.out.stat().st_size / 1e6:.1f} MB): "
        f"{meta['count']:,} candidates, {meta['min_rating']}–{meta['max_rating']}, "
        f"{meta['themes']} themes"
    )
    print(f"Skipped: {meta['skipped']}")
    print(f"Done in {time.time() - start:.1f}s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
