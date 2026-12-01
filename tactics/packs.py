"""Read and write pack JSON files."""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

from .build import BuildResult
from .config import (
    MANIFEST_PATH,
    PACK_DIR,
    PACK_FILES,
    PART1_TOTAL,
    PART1_TRACKS,
    PART2_COUNT,
    PART2_HI,
    PART2_LO,
    PART3_COUNT,
    PART3_HI,
    PART3_LO,
    SCHEMA_VERSION,
)
from .models import Selected


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024 * 8), b""):
            h.update(chunk)
    return h.hexdigest()


def selected_to_dict(s: Selected) -> dict:
    p = s.puzzle
    d: dict = {
        "id": p.id,
        "fen": p.fen,
        "start_fen": p.start_fen,
        "moves": list(p.moves),
        "solver_moves": list(p.solver_moves),
        "rating": p.rating,
        "rd": p.rd,
        "popularity": p.popularity,
        "plays": p.plays,
        "themes": sorted(p.themes),
        "game_url": p.game_url,
        "opening_tags": list(p.opening_tags),
    }
    if p.eco:
        d["eco"] = p.eco
    if s.track is not None:
        d["track"] = s.track
    if s.track_index is not None:
        d["track_index"] = s.track_index
    if s.curriculum_index is not None:
        d["curriculum_index"] = s.curriculum_index
    if s.ladder_index is not None:
        d["ladder_index"] = s.ladder_index
    if s.deck_index is not None:
        d["deck_index"] = s.deck_index
    if s.target_rating is not None:
        d["target_rating"] = round(s.target_rating, 1)
    if s.subtheme is not None:
        d["subtheme"] = s.subtheme
    return d


def _pack_meta(
    pack: str,
    title: str,
    description: str,
    count: int,
    lo: int,
    hi: int,
    *,
    actual_lo: int | None,
    actual_hi: int | None,
    seed: int,
    source_sha: str | None,
    sample_sha: str | None,
    extra: dict | None = None,
) -> dict:
    meta = {
        "schema_version": SCHEMA_VERSION,
        "pack": pack,
        "title": title,
        "description": description,
        "count": count,
        "rating_lo": lo,
        "rating_hi": hi,
        "actual_lo": actual_lo,
        "actual_hi": actual_hi,
        "seed": seed,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "source": "Lichess/chess-puzzles (Hugging Face Parquet mirror)",
        "source_url": "https://huggingface.co/datasets/Lichess/chess-puzzles",
        "source_license": "CC0",
        "sample_rows": 100_000,
        "source_sha256": source_sha,
        "sample_sha256": sample_sha,
    }
    if extra:
        meta.update(extra)
    return meta


def _part1_meta(
    part1_report: dict,
    *,
    seed: int,
    source_sha: str | None,
    sample_sha: str | None,
) -> dict:
    track_meta = [
        {"key": t.key, "label": t.label, "count": t.count}
        for t in PART1_TRACKS
    ]
    return _pack_meta(
        "p1",
        "Part 1 — Categorised tactics",
        f"{PART1_TOTAL:,} basic tactics in {len(PART1_TRACKS)} difficulty ladders.",
        PART1_TOTAL,
        min(t.lo for t in PART1_TRACKS),
        max(t.hi for t in PART1_TRACKS),
        actual_lo=part1_report["min_rating"],
        actual_hi=part1_report["max_rating"],
        seed=seed,
        source_sha=source_sha,
        sample_sha=sample_sha,
        extra={"tracks": track_meta, "mode": "curriculum"},
    )


def write_part1_pack(
    part1: list[Selected],
    part1_report: dict,
    *,
    seed: int,
    source_sha: str | None = None,
    sample_sha: str | None = None,
) -> dict:
    """Rewrite only ``part1.json`` and update its entry in ``manifest.json``."""
    PACK_DIR.mkdir(parents=True, exist_ok=True)
    path = PACK_FILES["p1"]
    meta1 = _part1_meta(
        part1_report,
        seed=seed,
        source_sha=source_sha,
        sample_sha=sample_sha,
    )
    payload = {
        "meta": meta1,
        "puzzles": [selected_to_dict(s) for s in part1],
    }
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=1),
        encoding="utf-8",
    )
    manifest = (
        json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
        if MANIFEST_PATH.exists()
        else {"schema_version": SCHEMA_VERSION, "packs": {}, "report": {}}
    )
    manifest["generated_at"] = datetime.now(timezone.utc).isoformat()
    manifest.setdefault("packs", {})["p1"] = {
        "file": path.name,
        "count": len(part1),
        "sha256": sha256_file(path),
        "bytes": path.stat().st_size,
    }
    manifest.setdefault("report", {})["part1"] = part1_report
    MANIFEST_PATH.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=1),
        encoding="utf-8",
    )
    return manifest


def write_packs(
    result: BuildResult,
    *,
    seed: int,
    source_sha: str | None = None,
    sample_sha: str | None = None,
) -> dict:
    PACK_DIR.mkdir(parents=True, exist_ok=True)
    generated = datetime.now(timezone.utc).isoformat()

    meta1 = _part1_meta(
        result.report["part1"],
        seed=seed,
        source_sha=source_sha,
        sample_sha=sample_sha,
    )
    meta2 = _pack_meta(
        "p2",
        "Part 2 — Mixed ladder",
        "1,101 uncategorised tactics, ordered by difficulty.",
        PART2_COUNT,
        PART2_LO,
        PART2_HI,
        actual_lo=result.report["part2"]["min_rating"],
        actual_hi=result.report["part2"]["max_rating"],
        seed=seed + 2,
        source_sha=source_sha,
        sample_sha=sample_sha,
        extra={"mode": "ladder", "shuffled": False},
    )
    meta3 = _pack_meta(
        "p3",
        "Part 3 — Test",
        "1,101 shuffled tactics for a practice test.",
        PART3_COUNT,
        PART3_LO,
        PART3_HI,
        actual_lo=result.report["part3"]["min_rating"],
        actual_hi=result.report["part3"]["max_rating"],
        seed=seed + 3,
        source_sha=source_sha,
        sample_sha=sample_sha,
        extra={"mode": "test", "shuffled": True},
    )

    payloads = {
        "p1": (PACK_FILES["p1"], meta1, result.part1),
        "p2": (PACK_FILES["p2"], meta2, result.part2),
        "p3": (PACK_FILES["p3"], meta3, result.part3),
    }
    pack_info: dict[str, dict] = {}
    for key, (path, meta, items) in payloads.items():
        payload = {
            "meta": meta,
            "puzzles": [selected_to_dict(s) for s in items],
        }
        path.write_text(
            json.dumps(payload, ensure_ascii=False, indent=1),
            encoding="utf-8",
        )
        pack_info[key] = {
            "file": path.name,
            "count": len(items),
            "sha256": sha256_file(path),
            "bytes": path.stat().st_size,
        }

    manifest = {
        "schema_version": SCHEMA_VERSION,
        "generated_at": generated,
        "seed": seed,
        "source": "Lichess/chess-puzzles (Hugging Face Parquet mirror)",
        "source_url": "https://huggingface.co/datasets/Lichess/chess-puzzles",
        "source_license": "CC0",
        "sample_rows": 100_000,
        "source_sha256": source_sha,
        "sample_sha256": sample_sha,
        "packs": pack_info,
        "report": result.report,
    }
    MANIFEST_PATH.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=1),
        encoding="utf-8",
    )
    return manifest


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))
