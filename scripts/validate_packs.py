"""Validate the generated packs: legal lines, mates, counts, uniqueness."""
from __future__ import annotations

from collections import Counter, defaultdict

import chess

from tactics.candidate_pool import track_matches
from tactics.config import (
    MAX_RATING,
    MIN_RATING,
    PACK_FILES,
    PART1_TOTAL,
    PART1_TRACK_BY_KEY,
    PART2_COUNT,
    PART3_COUNT,
)
from tactics.lichess import detect_sacrifice, normalize_fen
from tactics.packs import read_json
from tactics.phase3 import PHASE3_1_SIZE_COUNTS, PHASE3_LADDER_SET_GROUPS
from tactics.sampling import filter_match


def _replay(p: dict) -> tuple[chess.Board, chess.Board]:
    board = chess.Board(p["fen"])
    moves = p["moves"]
    if len(moves) < 2:
        raise ValueError("moves line too short")
    first = chess.Move.from_uci(moves[0])
    if first not in board.legal_moves:
        raise ValueError(f"first move {moves[0]} illegal")
    board.push(first)
    start_board = board.copy()
    if p["start_fen"] != board.fen():
        raise ValueError("start_fen mismatch")
    if list(p["solver_moves"]) != moves[1::2]:
        raise ValueError("solver_moves mismatch")
    for uci in moves[1:]:
        move = chess.Move.from_uci(uci)
        if move not in board.legal_moves:
            raise ValueError(f"solution move {uci} illegal")
        board.push(move)
    return board, start_board


def main() -> int:
    errors: list[str] = []
    warnings: list[str] = []
    packs = {k: read_json(v) for k, v in PACK_FILES.items()}
    all_ids: set[str] = set()
    all_fens: set[str] = set()

    expected = {
        "p2_1": PART1_TOTAL,
        "p3_1": sum(size * count for size, count in PHASE3_1_SIZE_COUNTS),
        "p3_2": PART2_COUNT,
        "p3_3": PART3_COUNT,
    }
    for key, pack in packs.items():
        puzzles = pack["puzzles"]
        if len(puzzles) != expected[key]:
            errors.append(f"{key}: count {len(puzzles)} != {expected[key]}")
        if pack["meta"].get("count") != len(puzzles):
            errors.append(f"{key}: meta count mismatch")
        if len({p["id"] for p in puzzles}) != len(puzzles):
            errors.append(f"{key}: duplicate puzzle IDs")
        if len({normalize_fen(p["start_fen"]) for p in puzzles}) != len(puzzles):
            errors.append(f"{key}: duplicate start FENs")
        if key in ("p3_1", "p3_2", "p3_3"):
            groups = PHASE3_1_SIZE_COUNTS if key == "p3_1" else PHASE3_LADDER_SET_GROUPS
            sizes = Counter(p.get("set_index") for p in puzzles)
            if Counter(sizes.values()) != dict(groups) or len(sizes) != pack["meta"].get("sets"):
                errors.append(f"{key}: set sizes do not match the configured distribution")
            slots = [(i, pos) for i in range(1, len(sizes) + 1) for pos in range(1, sizes[i] + 1)]
            if slots != [(p.get("set_index"), p.get("set_position")) for p in puzzles]:
                errors.append(f"{key}: invalid set order or position")
        for p in puzzles:
            if p["id"] in all_ids:
                errors.append(f"global duplicate id {p['id']}")
            all_ids.add(p["id"])
            nf = normalize_fen(p["start_fen"])
            if nf in all_fens:
                errors.append(f"global duplicate FEN {p['id']}")
            all_fens.add(nf)

    for key, pack in packs.items():
        meta = pack["meta"]
        puzzles = pack["puzzles"]
        ratings = [p["rating"] for p in puzzles]
        if ratings:
            if meta.get("actual_lo", meta.get("min_rating")) != min(ratings):
                errors.append(f"{key}: meta actual_lo mismatch")
            if meta.get("actual_hi", meta.get("max_rating")) != max(ratings):
                errors.append(f"{key}: meta actual_hi mismatch")
        for p in puzzles:
            if not (MIN_RATING <= p["rating"] <= MAX_RATING):
                errors.append(f"{key}/{p['id']}: rating out of bounds")
            try:
                final, start = _replay(p)
            except Exception as exc:
                errors.append(f"{key}/{p['id']}: {exc}")
                continue

            themes = set(p["themes"])
            solver_count = len(p["solver_moves"])
            mate_ns = [
                int(t[6:])
                for t in themes
                if t.startswith("mateIn") and t[6:].isdigit()
            ]
            if mate_ns:
                if not final.is_checkmate():
                    errors.append(f"{key}/{p['id']}: mate theme but final not mate")
                # The played line can be longer than the engine's shortest mate
                # (Lichess tags the position, but stores the game's line). A
                # mate theme always requires checkmate; it must also have at
                # least as many solver moves as the tag claims.
                if solver_count < min(mate_ns):
                    errors.append(
                        f"{key}/{p['id']}: mateIn{min(mate_ns)} but only "
                        f"{solver_count} solver moves"
                    )

            if key == "p2_1":
                track = PART1_TRACK_BY_KEY.get(p.get("track"))
                if track is None:
                    if p.get("track") != "extra":
                        errors.append(f"{key}/{p['id']}: unknown track {p.get('track')}")
                    continue
                if not track_matches(track, themes):
                    errors.append(f"{key}/{p['id']}: track theme missing")
                sub = p.get("subtheme")
                if sub in (None, "extra"):
                    continue
                bucket = next((b for b in track.sub_buckets if b.key == sub), None)
                if bucket is None:
                    errors.append(f"{key}/{p['id']}: unknown subtheme {sub}")
                elif not track_matches(bucket, themes) or not filter_match(
                    bucket.filter,
                    detect_sacrifice(start, p["solver_moves"][0]),
                    final.is_stalemate() or final.is_insufficient_material(),
                ):
                    errors.append(f"{key}/{p['id']}: {sub} subtheme mismatch")

        if key == "p2_1":
            by_track: dict[str, list[dict]] = defaultdict(list)
            for p in puzzles:
                by_track[p.get("track", "extra")].append(p)
            for track, items in by_track.items():
                items.sort(key=lambda p: p.get("track_index", 0))
                track_ratings = [p["rating"] for p in items]
                if track_ratings != sorted(track_ratings):
                    errors.append(f"{key}/{track}: ratings not non-decreasing")
            cindex = [p.get("curriculum_index") for p in puzzles]
            if sorted(x for x in cindex if x is not None) != list(range(len(puzzles))):
                errors.append(f"{key}: curriculum_index is not a 0..n-1 permutation")
        elif key == "p3_2":
            ordered = sorted(puzzles, key=lambda p: p.get("ladder_index", 0))
            ladder_ratings = [p["rating"] for p in ordered]
            if ladder_ratings != sorted(ladder_ratings):
                errors.append(f"{key}: ladder ratings not non-decreasing")
            if len({p.get("ladder_index") for p in puzzles}) != len(puzzles):
                errors.append(f"{key}: ladder_index not unique")
        elif key == "p3_3":
            if len({p.get("deck_index") for p in puzzles}) != len(puzzles):
                errors.append(f"{key}: deck_index not unique")
            if all(ratings[i] <= ratings[i + 1] for i in range(len(ratings) - 1)):
                errors.append(f"{key}: deck appears sorted, not shuffled")
            if len(set(ratings)) < 3:
                warnings.append(f"{key}: very little rating variety")

        if meta.get("actual_lo") is not None and meta["actual_lo"] < meta.get("rating_lo", 0):
            warnings.append(
                f"{key}: actual_lo {meta['actual_lo']} below requested {meta['rating_lo']}"
            )
        if meta.get("actual_hi") is not None and meta["actual_hi"] > meta.get("rating_hi", 0):
            warnings.append(
                f"{key}: actual_hi {meta['actual_hi']} above requested {meta['rating_hi']}"
            )

    print("Packs:")
    for key, pack in packs.items():
        r = [p["rating"] for p in pack["puzzles"]]
        themes = Counter()
        for p in pack["puzzles"]:
            themes.update(p["themes"])
        print(
            f"  {key}: {len(r)} puzzles, {min(r)}–{max(r)}, "
            f"top theme {themes.most_common(1)[0] if themes else '-'}"
        )
    print(f"Unique IDs: {len(all_ids)}")

    if warnings:
        print("\nWarnings:")
        for w in warnings:
            print(f"  - {w}")
    if errors:
        print(f"\nFAILED with {len(errors)} error(s):")
        for e in errors[:100]:
            print(f"  - {e}")
        if len(errors) > 100:
            print(f"  ... and {len(errors) - 100} more")
        return 1
    print("\nAll pack checks passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
