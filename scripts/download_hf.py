#!/usr/bin/env python3
"""Download the official Lichess puzzle dataset from its Hugging Face mirror.

The primary database.lichess.org host throttles single connections to a few
tens of KB/s, which makes the 300 MB file impractical to fetch here. Lichess
publishes the same CC0 dataset (updated monthly) as Parquet shards on Hugging
Face, which is both much faster and easier to sample.

Files are downloaded with resume support and verified by size.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import sys
import time
import urllib.request
from pathlib import Path

BASE = "https://huggingface.co/datasets/Lichess/chess-puzzles/resolve/main/data"
SHARDS = (
    ("train-00000-of-00003.parquet", 294_920_084),
    ("train-00001-of-00003.parquet", 294_813_162),
    ("train-00002-of-00003.parquet", 294_837_009),
)
DEFAULT_DIR = Path("data/raw/hf")
CHUNK = 1024 * 1024


def human(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} GB"


def fetch(name: str, size: int, out_dir: Path) -> Path:
    url = f"{BASE}/{name}"
    out = out_dir / name
    part = out.with_name(out.name + ".part")
    if out.exists() and out.stat().st_size == size:
        print(f"[{name}] already complete ({human(size)})")
        return out

    have = part.stat().st_size if part.exists() else 0
    if have >= size:
        part.replace(out)
        print(f"[{name}] complete")
        return out

    headers = {"User-Agent": "chess-tactics-player/0.1"}
    if have:
        headers["Range"] = f"bytes={have}-"
        print(f"[{name}] resuming at {human(have)}")
    else:
        print(f"[{name}] downloading {human(size)}")

    req = urllib.request.Request(url, headers=headers)
    start = time.time()
    last = start
    last_bytes = have
    with urllib.request.urlopen(req, timeout=120) as resp, part.open("ab" if have else "wb") as f:
        while True:
            chunk = resp.read(CHUNK)
            if not chunk:
                break
            f.write(chunk)
            have += len(chunk)
            now = time.time()
            if now - last >= 2.0:
                speed = (have - last_bytes) / (now - last)
                pct = have / size * 100
                print(
                    f"\r[{name}] {pct:6.2f}%  {human(have)} / {human(size)}  {human(speed)}/s",
                    end="",
                    flush=True,
                )
                last = now
                last_bytes = have
    print()
    if part.stat().st_size != size:
        raise RuntimeError(f"{name}: got {part.stat().st_size}, expected {size}")
    part.replace(out)
    print(f"[{name}] saved ({human(size)})")
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--dir", type=Path, default=DEFAULT_DIR)
    args = ap.parse_args()
    args.dir.mkdir(parents=True, exist_ok=True)

    with concurrent.futures.ThreadPoolExecutor(max_workers=len(SHARDS)) as ex:
        futures = [ex.submit(fetch, name, size, args.dir) for name, size in SHARDS]
        try:
            for fut in futures:
                fut.result()
        except Exception as exc:
            print(f"\nDownload failed: {exc}", file=sys.stderr)
            return 1
    print("All shards present.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
