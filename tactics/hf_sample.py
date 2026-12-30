"""Uniform sampling shared by the curriculum CSV and Admin candidate builders."""
from __future__ import annotations

import random
import time
from pathlib import Path

import pyarrow.parquet as pq

from .config import HF_SHARDS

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


def _puzzle_row(data: dict[str, list], i: int) -> dict:
    row = {name: values[i] for name, values in data.items()}
    game_id = (row.pop("GameId") or "").strip()
    row["GameUrl"] = f"https://lichess.org/{game_id}" if game_id else ""
    for name in ("Themes", "OpeningTags"):
        row[name] = " ".join(row[name] or [])
    row["DailyDate"] = ""
    return row


def sample_rows(directory: Path, size: int, seed: int, batch_size: int) -> tuple[list[dict], int]:
    """Use one reservoir across all shards. Convert only rows selected for a slot."""
    rng = random.Random(seed)
    reservoir: list[dict] = []
    rows = 0
    start = time.time()
    columns = [name for name in HEADER if name not in ("GameUrl", "DailyDate")]
    columns.append("GameId")
    for shard in HF_SHARDS:
        with pq.ParquetFile(directory / shard) as source:
            print(f"Scanning {shard} ({source.metadata.num_rows:,} rows)…")
            for batch in source.iter_batches(batch_size=batch_size, columns=columns):
                data = batch.to_pydict()
                for i in range(batch.num_rows):
                    rows += 1
                    if rows <= size:
                        reservoir.append(_puzzle_row(data, i))
                    else:
                        slot = rng.randrange(rows)
                        if slot < size:
                            reservoir[slot] = _puzzle_row(data, i)
        print(f"  scanned {rows:,} rows total ({time.time() - start:.0f}s)")
    return reservoir, rows
