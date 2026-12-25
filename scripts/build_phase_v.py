"""Build Phase V (Visualize) packs and verified Lichess lead-in histories.

Produces:
- data/packs/phase_v_0.json  (50 puzzles: 10 themes x 5, 1000-1500, depths 0,1,2,2,3)
- data/packs/phase_v_1.json  (324 puzzles: 9 bands x 4 sets x 9, 1200-2100, depths 0..8)
- data/visualize_phase_v.json (verified 3-ply/8-ply game lead-ins keyed by puzzle ID)
"""
from __future__ import annotations

import argparse
import json
import random
import sqlite3
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import chess

from tactics.analysis import classify_priority
from tactics.config import (
    CANDIDATES_DB,
    PACK_FILES,
    PART1_TRACK_BY_KEY,
    PHASE1_LEARN_FILE,
    PHASE1_PACK_FILES,
    PHASE_V_SEED,
    PREALIGNMENT_PACK_FILE,
    PV_0_FILE,
    PV_0_PLIES,
    PV_0_RATING_HI,
    PV_0_RATING_LO,
    PV_0_TRACKS,
    PV_1_BANDS,
    PV_1_FILE,
    PV_1_PLIES,
    PV_1_SET_SIZE,
    PV_1_SETS_PER_BAND,
    PV_HISTORIES_FILE,
    RELAXED_QUALITY,
    STRICT_QUALITY,
)
from tactics.lichess import normalize_fen
from tactics.visualize import extract_history, reference


def _reserved() -> tuple[set[str], set[str]]:
    ids: set[str] = set()
    fens: set[str] = set()

    def take(entry: dict) -> None:
        ids.add(entry["id"])
        fens.add(normalize_fen(entry["start_fen"]))

    for path in (*PACK_FILES.values(), *PHASE1_PACK_FILES.values(), PREALIGNMENT_PACK_FILE):
        if not path.exists():
            continue
        for entry in json.loads(path.read_text(encoding="utf-8")).get("puzzles", []):
            take(entry)
    if PHASE1_LEARN_FILE.exists():
        for chapter in json.loads(PHASE1_LEARN_FILE.read_text(encoding="utf-8")).get("chapters", []):
            for ex in chapter.get("examples", []):
                take(ex)
    return ids, fens


def _parse_ply(game_url: str) -> tuple[str, int] | None:
    if not game_url or "#" not in game_url:
        return None
    try:
        return reference({"game_url": game_url})
    except (ValueError, IndexError):
        return None


def _load_candidates(conn: sqlite3.Connection, reserved_ids: set[str], reserved_fens: set[str]) -> list[dict]:
    themes_by_id: dict[str, list[str]] = defaultdict(list)
    for cid, theme in conn.execute("SELECT candidate_id, theme FROM candidate_themes"):
        themes_by_id[cid].append(theme)

    rows = conn.execute(
        """
        SELECT id, fen, start_fen, moves, solver_moves, rating, rd, popularity, plays, game_url
        FROM candidates
        WHERE rating BETWEEN 1000 AND 2100
          AND popularity >= ?
          AND plays >= ?
          AND rd <= ?
        """,
        (RELAXED_QUALITY.min_popularity, RELAXED_QUALITY.min_plays, RELAXED_QUALITY.max_rd),
    )
    out: list[dict] = []
    for cid, fen, start_fen, moves, solver_moves, rating, rd, pop, plays, game_url in rows:
        if cid in reserved_ids:
            continue
        ref = _parse_ply(game_url)
        if not ref or ref[1] < 3:
            continue
        norm = normalize_fen(start_fen)
        if norm in reserved_fens:
            continue
        move_list = moves.split()
        solver_list = solver_moves.split()
        if not move_list or not solver_list or len(solver_list) > 4:
            continue
        themes = sorted(themes_by_id.get(cid, ()))
        out.append({
            "id": cid,
            "fen": fen,
            "start_fen": start_fen,
            "norm_fen": norm,
            "moves": move_list,
            "solver_moves": solver_list,
            "rating": rating,
            "rd": rd,
            "popularity": pop,
            "plays": plays,
            "game_url": game_url,
            "game_id": ref[0],
            "ply": ref[1],
            "themes": themes,
            "theme_set": set(themes),
            "side_to_move": "white" if chess.Board(start_fen).turn == chess.WHITE else "black",
            "strict": (
                pop >= STRICT_QUALITY.min_popularity
                and plays >= STRICT_QUALITY.min_plays
                and rd <= STRICT_QUALITY.max_rd
            ),
        })
    return out


def _matches_track(cand: dict, track_key: str) -> bool:
    track = PART1_TRACK_BY_KEY[track_key]
    ts = cand["theme_set"]
    return all(t in ts for t in track.themes) if track.match == "all" else any(t in ts for t in track.themes)


def _fetch_games(game_ids: list[str], batch_size: int = 200) -> dict[str, dict]:
    games: dict[str, dict] = {}
    unique = list(dict.fromkeys(game_ids))
    for i in range(0, len(unique), batch_size):
        chunk = unique[i:i + batch_size]
        req = Request(
            "https://lichess.org/api/games/export/_ids",
            data=",".join(chunk).encode("ascii"),
            headers={"Accept": "application/x-ndjson", "Content-Type": "text/plain"},
        )
        try:
            with urlopen(req, timeout=90) as resp:
                raw = resp.read()
        except HTTPError as exc:
            print(f"WARN: Lichess export batch {i // batch_size + 1} failed: HTTP {exc.code}")
            continue
        for line in raw.splitlines():
            if line.strip():
                g = json.loads(line)
                games[g["id"]] = g
        print(f"Fetched {len(games)} / {len(unique)} games")
    return games


def _pick_and_verify(
    pool: list[dict],
    needed: int,
    plies: int,
    used_ids: set[str],
    used_fens: set[str],
    games: dict[str, dict],
    *,
    offline_only: bool = False,
) -> list[tuple[dict, dict]]:
    picked: list[tuple[dict, dict]] = []
    # Fetch in chunks of backup candidates so deleted/bad games get swapped cleanly.
    cursor = 0
    while len(picked) < needed and cursor < len(pool):
        remaining = needed - len(picked)
        batch_cands: list[dict] = []
        while cursor < len(pool) and len(batch_cands) < max(remaining * 2, 16):
            c = pool[cursor]
            cursor += 1
            if c["id"] in used_ids or c["norm_fen"] in used_fens:
                continue
            batch_cands.append(c)
        if not batch_cands:
            break
        missing = [c["game_id"] for c in batch_cands if c["game_id"] not in games]
        if missing and not offline_only:
            games.update(_fetch_games(missing))
        for c in batch_cands:
            if len(picked) >= needed:
                break
            if c["id"] in used_ids or c["norm_fen"] in used_fens:
                continue
            game = games.get(c["game_id"])
            if not game:
                continue
            try:
                hist = extract_history(c, game, plies=plies)
            except (ValueError, KeyError, IndexError):
                continue
            used_ids.add(c["id"])
            used_fens.add(c["norm_fen"])
            picked.append((c, hist))
    if len(picked) < needed:
        raise RuntimeError(f"Only verified {len(picked)} / {needed} candidates (plies={plies})")
    return picked


def _public_entry(cand: dict, extra: dict) -> dict:
    return {
        "id": cand["id"],
        "fen": cand["fen"],
        "start_fen": cand["start_fen"],
        "moves": cand["moves"],
        "solver_moves": cand["solver_moves"],
        "rating": cand["rating"],
        "rd": cand["rd"],
        "popularity": cand["popularity"],
        "plays": cand["plays"],
        "themes": cand["themes"],
        "game_url": cand["game_url"],
        "side_to_move": cand["side_to_move"],
        "solver_move_count": len(cand["solver_moves"]),
        **extra,
    }


def _rank_pool(items: list[dict], rng: random.Random, *, prefer_categorized: bool = False) -> list[dict]:
    items = list(items)
    rng.shuffle(items)
    if prefer_categorized:
        items.sort(
            key=lambda c: (
                0 if c["strict"] else 1,
                0 if len(c["solver_moves"]) <= 3 else 1,
                0 if classify_priority(c["themes"]) != "other" else 1,
            )
        )
    else:
        items.sort(key=lambda c: (0 if c["strict"] else 1, 0 if len(c["solver_moves"]) <= 3 else 1))
    return items


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--games", type=Path, help="Optional cached Lichess NDJSON games export")
    parser.add_argument("--save-games", type=Path, help="Save fetched NDJSON games to this path")
    parser.add_argument("--offline", action="store_true", help="Do not call Lichess API")
    args = parser.parse_args()

    rng = random.Random(PHASE_V_SEED)
    reserved_ids, reserved_fens = _reserved()
    print(f"Reserved existing puzzles: {len(reserved_ids)} IDs, {len(reserved_fens)} FENs")

    conn = sqlite3.connect(CANDIDATES_DB)
    try:
        candidates = _load_candidates(conn, reserved_ids, reserved_fens)
    finally:
        conn.close()
    print(f"Loaded {len(candidates)} eligible candidates (1000-2100, ply>=3)")

    games: dict[str, dict] = {}
    if args.games and args.games.exists():
        for line in args.games.read_bytes().splitlines():
            if line.strip():
                g = json.loads(line)
                games[g["id"]] = g
        print(f"Loaded {len(games)} cached games from {args.games}")

    used_ids = set(reserved_ids)
    used_fens = set(reserved_fens)
    histories: dict[str, dict] = {}

    # V.0: First 10 tracks x 5 puzzles, rating 1000-1500, depths (0, 1, 2, 2, 3)
    pv0_entries: list[dict] = []
    # Process scarcer tracks first so abundant themes don't starve rare ones.
    v0_pools = {
        tk: [c for c in candidates if PV_0_RATING_LO <= c["rating"] <= PV_0_RATING_HI and _matches_track(c, tk)]
        for tk in PV_0_TRACKS
    }
    picked_by_track: dict[str, list[tuple[dict, dict]]] = {}
    for tk in sorted(PV_0_TRACKS, key=lambda k: len(v0_pools[k])):
        ranked = _rank_pool(v0_pools[tk], rng)
        picked_by_track[tk] = _pick_and_verify(
            ranked, len(PV_0_PLIES), 3, used_ids, used_fens, games, offline_only=args.offline
        )
        print(f"V.0 {tk}: verified {len(picked_by_track[tk])} / {len(PV_0_PLIES)} (pool={len(ranked)})")

    for tk in PV_0_TRACKS:
        for i, (cand, hist) in enumerate(picked_by_track[tk]):
            histories[cand["id"]] = hist
            pv0_entries.append(
                _public_entry(
                    cand,
                    {
                        "track": tk,
                        "track_index": i + 1,
                        "curriculum_index": len(pv0_entries) + 1,
                        "depth": PV_0_PLIES[i],
                    },
                )
            )

    # V.1: 9 bands x 4 sets x 9 puzzles, shuffled within each set, depths 0..8
    pv1_entries: list[dict] = []
    set_index = 0
    for lo, hi in PV_1_BANDS:
        upper_ok = (lambda r, h=hi: r <= h) if hi == PV_1_BANDS[-1][1] else (lambda r, h=hi: r < h)
        band_pool = [c for c in candidates if c["ply"] >= 8 and lo <= c["rating"] and upper_ok(c["rating"])]
        ranked = _rank_pool(band_pool, rng, prefer_categorized=True)
        need = PV_1_SETS_PER_BAND * PV_1_SET_SIZE
        chosen = _pick_and_verify(ranked, need, 8, used_ids, used_fens, games, offline_only=args.offline)
        band_label = f"{lo}-{hi}"
        print(f"V.1 {band_label}: verified {len(chosen)} / {need} (pool={len(ranked)})")
        for s in range(PV_1_SETS_PER_BAND):
            set_index += 1
            chunk = chosen[s * PV_1_SET_SIZE:(s + 1) * PV_1_SET_SIZE]
            rng.shuffle(chunk)
            for pos, (cand, hist) in enumerate(chunk):
                histories[cand["id"]] = hist
                cat = classify_priority(cand["themes"])
                pv1_entries.append(
                    _public_entry(
                        cand,
                        {
                            "track": cat,
                            "band": band_label,
                            "band_index": s + 1,
                            "set_index": set_index,
                            "set_position": pos + 1,
                            "depth": PV_1_PLIES[pos],
                        },
                    )
                )

    if args.save_games:
        args.save_games.parent.mkdir(parents=True, exist_ok=True)
        with args.save_games.open("w", encoding="utf-8") as f:
            for g in games.values():
                f.write(json.dumps(g) + "\n")
        print(f"Saved {len(games)} games to {args.save_games}")

    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    PV_0_FILE.write_text(
        json.dumps(
            {
                "pack": "pv_0",
                "title": "Visualize · V.0 Trial",
                "seed": PHASE_V_SEED,
                "generated_at": now,
                "meta": {
                    "count": len(pv0_entries),
                    "tracks": list(PV_0_TRACKS),
                    "plies": list(PV_0_PLIES),
                    "rating_min": min(e["rating"] for e in pv0_entries),
                    "rating_max": max(e["rating"] for e in pv0_entries),
                },
                "puzzles": pv0_entries,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    PV_1_FILE.write_text(
        json.dumps(
            {
                "pack": "pv_1",
                "title": "Visualize · V.1 Elementary",
                "seed": PHASE_V_SEED,
                "generated_at": now,
                "meta": {
                    "count": len(pv1_entries),
                    "sets": set_index,
                    "set_size": PV_1_SET_SIZE,
                    "sets_per_band": PV_1_SETS_PER_BAND,
                    "bands": [f"{lo}-{hi}" for lo, hi in PV_1_BANDS],
                    "plies": list(PV_1_PLIES),
                    "rating_min": min(e["rating"] for e in pv1_entries),
                    "rating_max": max(e["rating"] for e in pv1_entries),
                },
                "puzzles": pv1_entries,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    PV_HISTORIES_FILE.write_text(json.dumps(histories, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {PV_0_FILE} ({len(pv0_entries)}), {PV_1_FILE} ({len(pv1_entries)}), {PV_HISTORIES_FILE} ({len(histories)})")


if __name__ == "__main__":
    main()
