#!/usr/bin/env python3
"""Build the Admin Mode replacement pool (default target: 400,000 puzzles).

This is a separate, larger uniform sample of the Lichess database. It is only
used by Admin Mode to find similar-rated replacements; the curated packs are
never rebuilt from it.

    python -m scripts.build_candidates
    python -m scripts.build_candidates --rows 400000 --seed 20261141
"""
from __future__ import annotations

import argparse
import json
import random
import sys
import time
from pathlib import Path

import pyarrow.parquet as pq

from tactics.candidate_build import write_candidate_db
from tactics.config import (
    CANDIDATE_SEED,
    CANDIDATE_TARGET,
    CANDIDATES_DB,
    HF_DIR,
    HF_SHARDS,
    PACK_FILES,
)
from tactics.lichess import parse_puzzle, normalize_fen

COLUMNS = (
    "PuzzleId",
    "FEN",
    "Moves",
    "Rating",
    "RatingDeviation",
    "Popularity",
    "NbPlays",
    "Themes",
    "GameId",
    "OpeningTags",
)


def load_pack_ids() -> tuple[set[str], set[str]]:
    ids: set[str] = set()
    fens: set[str] = set()
    for path in PACK_FILES.values():
        payload = json.loads(path.read_text(encoding="utf-8"))
        for p in payload["puzzles"]:
            ids.add(p["id"])
            fens.add(normalize_fen(p["start_fen"]))
    return ids, fens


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

    pack_ids, pack_fens = load_pack_ids()
    raw_size = max(args.rows, int(args.rows / max(0.1, args.valid_ratio)))
    print(
        f"Sampling {raw_size:,} raw rows for a {args.rows:,}-puzzle pool "
        f"(excluding {len(pack_ids):,} pack ids)…"
    )

    rng = random.Random(args.seed)
    reservoir: list[tuple] = []
    rows = 0
    start = time.time()

    for shard in HF_SHARDS:
        path = args.dir / shard
        pf = pq.ParquetFile(path)
        print(f"Scanning {shard} ({pf.metadata.num_rows:,} rows)…")
        for batch in pf.iter_batches(batch_size=args.batch, columns=list(COLUMNS)):
            data = {
                name: batch.column(i).to_pylist()
                for i, name in enumerate(batch.schema.names)
            }
            n = batch.num_rows
            for i in range(n):
                rows += 1
                if len(reservoir) < raw_size:
                    reservoir.append(tuple(data[name][i] for name in COLUMNS))
                else:
                    j = rng.randrange(rows)
                    if j < raw_size:
                        reservoir[j] = tuple(data[name][i] for name in COLUMNS)
        print(f"  scanned {rows:,} rows ({time.time() - start:.0f}s)")

    print(f"Parsing {len(reservoir):,} sampled rows…")
    puzzles = []
    invalid = 0
    for rec in reservoir:
        row = {
            "PuzzleId": rec[0],
            "FEN": rec[1],
            "Moves": rec[2],
            "Rating": rec[3],
            "RatingDeviation": rec[4],
            "Popularity": rec[5],
            "NbPlays": rec[6],
            "Themes": " ".join(rec[7] or []),
            "GameUrl": f"https://lichess.org/{rec[8]}" if rec[8] else "",
            "OpeningTags": " ".join(rec[9] or []),
            "DailyDate": "",
        }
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
