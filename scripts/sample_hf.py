"""Take a strict, uniform 100k reservoir sample from the Hugging Face Parquet
mirror of the Lichess puzzle database.

The sample is uniform over the full 6.1M-row dataset: every puzzle has the same
probability of inclusion, regardless of rating or theme. Sampling happens before
any filtering, exactly as decided in the plan.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import random
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import pyarrow.parquet as pq

from tactics.config import SAMPLE_META_PATH, SAMPLE_PATH, SAMPLE_SEED, SAMPLE_SIZE

HF_DIR = Path("data/raw/hf")
SHARDS = (
    "train-00000-of-00003.parquet",
    "train-00001-of-00003.parquet",
    "train-00002-of-00003.parquet",
)
COLUMNS = (
    "PuzzleId",
    "GameId",
    "FEN",
    "Moves",
    "Rating",
    "RatingDeviation",
    "Popularity",
    "NbPlays",
    "Themes",
    "OpeningTags",
)
HEADER = [
    "PuzzleId",
    "FEN",
    "Moves",
    "Rating",
    "RatingDeviation",
    "Popularity",
    "NbPlays",
    "Themes",
    "GameUrl",
    "OpeningTags",
    "DailyDate",
]


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024 * 8), b""):
            h.update(chunk)
    return h.hexdigest()


def row_to_csv(rec: dict) -> list[str]:
    game_id = (rec.get("GameId") or "").strip()
    game_url = f"https://lichess.org/{game_id}" if game_id else ""
    themes = rec.get("Themes") or []
    openings = rec.get("OpeningTags") or []
    return [
        rec["PuzzleId"],
        rec["FEN"],
        rec["Moves"],
        str(rec["Rating"]),
        str(rec["RatingDeviation"]),
        str(rec["Popularity"]),
        str(rec["NbPlays"]),
        " ".join(themes),
        game_url,
        " ".join(openings),
        "",
    ]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--dir", type=Path, default=HF_DIR)
    ap.add_argument("--out", type=Path, default=SAMPLE_PATH)
    ap.add_argument("--meta", type=Path, default=SAMPLE_META_PATH)
    ap.add_argument("--size", type=int, default=SAMPLE_SIZE)
    ap.add_argument("--seed", type=int, default=SAMPLE_SEED)
    ap.add_argument("--batch", type=int, default=50_000)
    args = ap.parse_args()

    missing = [s for s in SHARDS if not (args.dir / s).exists()]
    if missing:
        print(f"Missing shards in {args.dir}: {', '.join(missing)}", file=sys.stderr)
        print("Run: python scripts/download_hf.py", file=sys.stderr)
        return 1

    rng = random.Random(args.seed)
    reservoir: list[list[str]] = []
    rows = 0
    start = time.time()

    for shard in SHARDS:
        path = args.dir / shard
        pf = pq.ParquetFile(path)
        print(f"Scanning {shard} ({pf.metadata.num_rows:,} rows)…")
        for batch in pf.iter_batches(batch_size=args.batch, columns=list(COLUMNS)):
            data = {name: batch.column(i).to_pylist() for i, name in enumerate(batch.schema.names)}
            n = batch.num_rows
            for i in range(n):
                rows += 1
                if len(reservoir) < args.size:
                    reservoir.append(row_to_csv({k: v[i] for k, v in data.items()}))
                else:
                    j = rng.randrange(rows)
                    if j < args.size:
                        reservoir[j] = row_to_csv({k: v[i] for k, v in data.items()})
        print(f"  scanned {rows:,} rows total ({time.time() - start:.0f}s)")

    if len(reservoir) < args.size:
        print(
            f"Only {len(reservoir):,} rows available, requested {args.size:,}",
            file=sys.stderr,
        )
        return 1

    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(HEADER)
        writer.writerows(reservoir)

    meta = {
        "seed": args.seed,
        "requested_size": args.size,
        "sample_size": len(reservoir),
        "rows_scanned": rows,
        "header": HEADER,
        "source": "Hugging Face mirror of the official Lichess puzzle database",
        "source_dataset": "Lichess/chess-puzzles",
        "source_license": "CC0",
        "shards": {
            s: {
                "bytes": (args.dir / s).stat().st_size,
                "sha256": sha256_file(args.dir / s),
            }
            for s in SHARDS
        },
        "sample_sha256": sha256_file(args.out),
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    args.meta.write_text(json.dumps(meta, indent=1), encoding="utf-8")

    print(f"Wrote {args.out} ({args.out.stat().st_size / 1e6:.1f} MB)")
    print(f"Sample SHA256: {meta['sample_sha256']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
