"""Priority-exclusive tactical category analysis across packs and the 100k sample."""
from __future__ import annotations

import csv
import json
import sqlite3
from collections import Counter
from pathlib import Path

from .config import (
    CANDIDATES_DB,
    PART1_TRACKS,
    SAMPLE_PATH,
    STRICT_QUALITY,
    WORK_DIR,
)

ANALYSIS_CACHE_PATH = WORK_DIR / "category_analysis.json"

# Exact priority order matching PART1_TRACKS (Attacking the king merged into one).
PRIORITY_CATEGORIES: tuple[tuple[str, str, frozenset[str]], ...] = tuple(
    (t.key, t.label, frozenset(t.themes)) for t in PART1_TRACKS
)


def classify_priority(themes: set[str] | frozenset[str] | list[str]) -> str:
    """Return the single highest-priority category key matching ``themes``."""
    theme_set = set(themes)
    for key, _, tags in PRIORITY_CATEGORIES:
        if theme_set & tags:
            return key
    return "other"


def analyze_entries(entries: list[dict]) -> dict:
    """Compute priority-exclusive counts and rating bands for a list of pack entries."""
    prio_counts: Counter[str] = Counter()
    assigned_counts: Counter[str] = Counter()
    bands: dict[str, list[int]] = {k: [0, 0, 0, 0] for k, _, _ in PRIORITY_CATEGORIES}
    bands["other"] = [0, 0, 0, 0]

    for entry in entries:
        key = classify_priority(entry.get("themes") or [])
        prio_counts[key] += 1
        if entry.get("track"):
            assigned_counts[entry["track"]] += 1
        r = int(entry.get("rating") or 0)
        b = 0 if r < 1600 else 1 if r < 1900 else 2 if r < 2100 else 3
        bands[key][b] += 1

    return {
        "total": len(entries),
        "priority": dict(prio_counts),
        "assigned": dict(assigned_counts),
        "bands": bands,
    }


def compute_sample_analysis(sample_path: Path = SAMPLE_PATH) -> dict | None:
    """Compute priority-exclusive counts on the 100k sample CSV."""
    if not sample_path.exists():
        return None
    all_counts: Counter[str] = Counter()
    strict_p1_counts: Counter[str] = Counter()
    total_rows = 0
    strict_p1_total = 0

    with sample_path.open("r", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            total_rows += 1
            themes = set(row["Themes"].split())
            key = classify_priority(themes)
            all_counts[key] += 1

            moves = row["Moves"].split()
            solver_moves = len(moves[1::2])
            rating = int(row["Rating"])
            rd = int(row["RatingDeviation"])
            pop = int(row["Popularity"])
            plays = int(row["NbPlays"])
            if (
                1 <= solver_moves <= 3
                and pop >= STRICT_QUALITY.min_popularity
                and plays >= STRICT_QUALITY.min_plays
                and rd <= STRICT_QUALITY.max_rd
                and 1200 <= rating <= 2300
            ):
                strict_p1_counts[key] += 1
                strict_p1_total += 1

    return {
        "sample_total": total_rows,
        "sample_priority": dict(all_counts),
        "strict_p1_total": strict_p1_total,
        "strict_p1_priority": dict(strict_p1_counts),
    }


def compute_candidates_analysis(db_path: Path = CANDIDATES_DB) -> dict | None:
    """Compute priority-exclusive counts on the 400k replacement pool SQLite DB."""
    if not db_path.exists():
        return None
    con = sqlite3.connect(f"file:{db_path.as_posix()}?mode=ro", uri=True)
    try:
        assigned: dict[str, str] = {}
        for key, _, tags in PRIORITY_CATEGORIES:
            marks = ", ".join("?" for _ in tags)
            rows = con.execute(
                f"SELECT DISTINCT candidate_id FROM candidate_themes WHERE theme IN ({marks})",
                tuple(tags),
            ).fetchall()
            for (cid,) in rows:
                if cid not in assigned:
                    assigned[cid] = key
        all_ids = [r[0] for r in con.execute("SELECT id FROM candidates").fetchall()]
        counts = Counter(assigned.get(cid, "other") for cid in all_ids)
        return {
            "candidates_total": len(all_ids),
            "candidates_priority": dict(counts),
        }
    finally:
        con.close()


def load_or_compute_sample_analysis(cache_path: Path = ANALYSIS_CACHE_PATH) -> dict | None:
    if cache_path.exists():
        try:
            data = json.loads(cache_path.read_text(encoding="utf-8"))
            expected_keys = {k for k, _, _ in PRIORITY_CATEGORIES} | {"other"}
            if (
                set(data.get("sample_priority", {})) <= expected_keys
                and "strict_p1_total" in data
                and (not CANDIDATES_DB.exists() or "candidates_total" in data)
            ):
                return data
        except (OSError, json.JSONDecodeError):
            pass
    computed = compute_sample_analysis() or {}
    cand = compute_candidates_analysis()
    if cand:
        computed.update(cand)
    if not computed:
        return None
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    cache_path.write_text(json.dumps(computed, indent=1), encoding="utf-8")
    return computed


def build_report(p1_entries: list[dict], all_entries: list[dict]) -> dict:
    p1 = analyze_entries(p1_entries)
    all_packs = analyze_entries(all_entries)
    sample = load_or_compute_sample_analysis()

    rows = []
    for idx, (key, label, tags) in enumerate(PRIORITY_CATEGORIES, start=1):
        p1_prio = p1["priority"].get(key, 0)
        p1_assigned = p1["assigned"].get(key, 0)
        rows.append(
            {
                "priority": idx,
                "key": key,
                "label": label,
                "themes": sorted(tags),
                "p1_assigned": p1_assigned,
                "p1_priority": p1_prio,
                "p1_pct": (p1_prio / p1["total"] * 100.0) if p1["total"] else 0.0,
                "p1_bands": p1["bands"].get(key, [0, 0, 0, 0]),
                "all_packs_priority": all_packs["priority"].get(key, 0),
                "sample_priority": sample["sample_priority"].get(key, 0) if sample and "sample_priority" in sample else None,
                "sample_pct": (
                    sample["sample_priority"].get(key, 0) / sample["sample_total"] * 100.0
                    if sample and sample.get("sample_total") and "sample_priority" in sample
                    else None
                ),
                "strict_p1_priority": sample["strict_p1_priority"].get(key, 0) if sample and "strict_p1_priority" in sample else None,
                "candidates_priority": sample["candidates_priority"].get(key, 0) if sample and "candidates_priority" in sample else None,
                "candidates_pct": (
                    sample["candidates_priority"].get(key, 0) / sample["candidates_total"] * 100.0
                    if sample and sample.get("candidates_total")
                    else None
                ),
            }
        )

    other_row = {
        "priority": None,
        "key": "other",
        "label": "Other / Uncategorised",
        "themes": [],
        "p1_assigned": 0,
        "p1_priority": p1["priority"].get("other", 0),
        "p1_pct": (p1["priority"].get("other", 0) / p1["total"] * 100.0) if p1["total"] else 0.0,
        "p1_bands": p1["bands"].get("other", [0, 0, 0, 0]),
        "all_packs_priority": all_packs["priority"].get("other", 0),
        "sample_priority": sample["sample_priority"].get("other", 0) if sample and "sample_priority" in sample else None,
        "sample_pct": (
            sample["sample_priority"].get("other", 0) / sample["sample_total"] * 100.0
            if sample and sample.get("sample_total")
            else None
        ),
        "strict_p1_priority": sample["strict_p1_priority"].get("other", 0) if sample and "strict_p1_priority" in sample else None,
        "candidates_priority": sample["candidates_priority"].get("other", 0) if sample and "candidates_priority" in sample else None,
        "candidates_pct": (
            sample["candidates_priority"].get("other", 0) / sample["candidates_total"] * 100.0
            if sample and sample.get("candidates_total")
            else None
        ),
    }

    return {
        "rows": rows,
        "other": other_row,
        "totals": {
            "p1": p1["total"],
            "all_packs": all_packs["total"],
            "sample": sample.get("sample_total") if sample else None,
            "strict_p1": sample.get("strict_p1_total") if sample else None,
            "candidates": sample.get("candidates_total") if sample else None,
        },
    }
