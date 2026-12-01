"""Validate the generated packs: legal lines, mates, counts, uniqueness."""
from __future__ import annotations

import json
import sys
from collections import Counter, defaultdict

import chess

from tactics.config import (
    ATTACKING_THEMES,
    MAX_RATING,
    MIN_RATING,
    PACK_FILES,
    PART1_TOTAL,
    PART1_TRACK_BY_KEY,
    PART2_COUNT,
    PART3_COUNT,
)
from tactics.lichess import detect_sacrifice, normalize_fen


def _load(path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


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
    packs = {k: _load(v) for k, v in PACK_FILES.items()}
    all_ids: set[str] = set()
    all_fens: set[str] = set()

    expected = {"p1": PART1_TOTAL, "p2": PART2_COUNT, "p3": PART3_COUNT}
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
            if meta.get("actual_lo") != min(ratings):
                errors.append(f"{key}: meta actual_lo mismatch")
            if meta.get("actual_hi") != max(ratings):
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

            if key == "p1":
                track = p.get("track")
                if track not in PART1_TRACK_BY_KEY and track != "extra":
                    errors.append(f"{key}/{p['id']}: unknown track {track}")
                elif track in PART1_TRACK_BY_KEY:
                    expected_themes = PART1_TRACK_BY_KEY[track].themes
                    if not any(t in themes for t in expected_themes):
                        errors.append(f"{key}/{p['id']}: track theme missing")
                sub = p.get("subtheme")
                if sub == "f_sac":
                    if not any(s in detect_sacrifice(start, p["solver_moves"][0]) for s in ("f7", "f2")):
                        errors.append(f"{key}/{p['id']}: f_sac subtheme mismatch")
                elif sub == "g_h_sac":
                    if not any(
                        s in detect_sacrifice(start, p["solver_moves"][0])
                        for s in ("g7", "h7", "g2", "h2")
                    ):
                        errors.append(f"{key}/{p['id']}: g_h_sac subtheme mismatch")
                elif sub == "draw_trick":
                    if not (final.is_stalemate() or final.is_insufficient_material()):
                        errors.append(f"{key}/{p['id']}: draw_trick subtheme mismatch")
                elif sub == "king_cover":
                    if "kingsideAttack" not in themes or "sacrifice" not in themes:
                        errors.append(f"{key}/{p['id']}: king_cover subtheme mismatch")
                elif sub == "queenside_attack":
                    if "queensideAttack" not in themes:
                        errors.append(f"{key}/{p['id']}: queenside_attack subtheme mismatch")
                elif sub == "exposed_king":
                    if "exposedKing" not in themes:
                        errors.append(f"{key}/{p['id']}: exposed_king subtheme mismatch")
                elif sub == "defensive_move":
                    if not ({"defensiveMove", "equality"} & themes):
                        errors.append(f"{key}/{p['id']}: defensive_move subtheme mismatch")
                elif sub == "discovered_check":
                    if not ({"discoveredCheck", "doubleCheck"} & themes):
                        errors.append(f"{key}/{p['id']}: discovered_check subtheme mismatch")
                elif sub == "discovered_attack":
                    if "discoveredAttack" not in themes:
                        errors.append(f"{key}/{p['id']}: discovered_attack subtheme mismatch")
                elif sub == "pin":
                    if "pin" not in themes:
                        errors.append(f"{key}/{p['id']}: pin subtheme mismatch")
                elif sub == "skewer":
                    if "skewer" not in themes:
                        errors.append(f"{key}/{p['id']}: skewer subtheme mismatch")
                elif sub == "interference":
                    if "interference" not in themes:
                        errors.append(f"{key}/{p['id']}: interference subtheme mismatch")
                elif sub == "deflection":
                    if "deflection" not in themes:
                        errors.append(f"{key}/{p['id']}: deflection subtheme mismatch")
                elif sub == "attraction":
                    if "attraction" not in themes:
                        errors.append(f"{key}/{p['id']}: attraction subtheme mismatch")
                elif sub == "clearance":
                    if "clearance" not in themes:
                        errors.append(f"{key}/{p['id']}: clearance subtheme mismatch")
                elif sub == "remove_defender":
                    if "capturingDefender" not in themes:
                        errors.append(f"{key}/{p['id']}: remove_defender subtheme mismatch")
                elif sub == "intermezzo":
                    if "intermezzo" not in themes:
                        errors.append(f"{key}/{p['id']}: intermezzo subtheme mismatch")
                elif sub == "zugzwang":
                    if "zugzwang" not in themes:
                        errors.append(f"{key}/{p['id']}: zugzwang subtheme mismatch")
                elif sub == "quiet_move":
                    if "quietMove" not in themes:
                        errors.append(f"{key}/{p['id']}: quiet_move subtheme mismatch")
                elif sub == "trapped_piece":
                    if "trappedPiece" not in themes:
                        errors.append(f"{key}/{p['id']}: trapped_piece subtheme mismatch")
                elif sub == "xray_attack":
                    if "xRayAttack" not in themes:
                        errors.append(f"{key}/{p['id']}: xray_attack subtheme mismatch")
                elif sub not in (None, "extra"):
                    errors.append(f"{key}/{p['id']}: unknown subtheme {sub}")

        if key == "p1":
            by_track: dict[str, list[dict]] = defaultdict(list)
            for p in puzzles:
                by_track[p.get("track", "extra")].append(p)
            for track, items in by_track.items():
                items.sort(key=lambda p: p.get("track_index", 0))
                track_ratings = [p["rating"] for p in items]
                if track_ratings != sorted(track_ratings):
                    errors.append(f"p1/{track}: ratings not non-decreasing")
            cindex = [p.get("curriculum_index") for p in puzzles]
            if sorted(x for x in cindex if x is not None) != list(range(len(puzzles))):
                errors.append("p1: curriculum_index is not a 0..n-1 permutation")
        elif key == "p2":
            ordered = sorted(puzzles, key=lambda p: p.get("ladder_index", 0))
            ladder_ratings = [p["rating"] for p in ordered]
            if ladder_ratings != sorted(ladder_ratings):
                errors.append("p2: ladder ratings not non-decreasing")
            if len({p.get("ladder_index") for p in puzzles}) != len(puzzles):
                errors.append("p2: ladder_index not unique")
        elif key == "p3":
            if len({p.get("deck_index") for p in puzzles}) != len(puzzles):
                errors.append("p3: deck_index not unique")
            if all(ratings[i] <= ratings[i + 1] for i in range(len(ratings) - 1)):
                errors.append("p3: deck appears sorted, not shuffled")
            if len(set(ratings)) < 3:
                warnings.append("p3: very little rating variety")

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
