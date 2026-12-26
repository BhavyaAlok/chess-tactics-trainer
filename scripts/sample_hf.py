"""Take a strict, uniform 100k reservoir sample from the Hugging Face Parquet
mirror of the Lichess puzzle database.

The sample is uniform over the full 6.1M-row dataset: every puzzle has the same
probability of inclusion, regardless of rating or theme. Sampling happens before
any filtering, exactly as decided in the plan.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from tactics.config import HF_DIR, HF_SHARDS, SAMPLE_META_PATH, SAMPLE_PATH, SAMPLE_SEED, SAMPLE_SIZE
from tactics.hf_sample import HEADER, sample_rows
from tactics.packs import sha256_file


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--dir", type=Path, default=HF_DIR)
    ap.add_argument("--out", type=Path, default=SAMPLE_PATH)
    ap.add_argument("--meta", type=Path, default=SAMPLE_META_PATH)
    ap.add_argument("--size", type=int, default=SAMPLE_SIZE)
    ap.add_argument("--seed", type=int, default=SAMPLE_SEED)
    ap.add_argument("--batch", type=int, default=50_000)
    args = ap.parse_args()

    missing = [s for s in HF_SHARDS if not (args.dir / s).exists()]
    if missing:
        print(f"Missing shards in {args.dir}: {', '.join(missing)}", file=sys.stderr)
        print("Run: python scripts/download_hf.py", file=sys.stderr)
        return 1

    reservoir, rows = sample_rows(args.dir, args.size, args.seed, args.batch)

    if len(reservoir) < args.size:
        print(
            f"Only {len(reservoir):,} rows available, requested {args.size:,}",
            file=sys.stderr,
        )
        return 1

    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=HEADER)
        writer.writeheader()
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
            for s in HF_SHARDS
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
