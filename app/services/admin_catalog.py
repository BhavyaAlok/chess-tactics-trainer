"""Admin Mode catalogue: filtering, paging and per-puzzle detail data."""
from __future__ import annotations

import math
from urllib.parse import urlencode

import chess
import chess.svg

from app import progress
from app.content import admin_state, candidates
from app.content.store import store
from app.domain import game, packs
from tactics.config import PART1_TRACK_BY_KEY

GENERIC_THEMES = frozenset(
    {
        "advantage", "attacking", "beginner", "crushing", "daily", "endgame",
        "equal", "equality", "intermediate", "long", "master", "mate",
        "middlegame", "oneMove", "opening", "puzzle", "short", "veryLong",
    }
)  # fmt: skip
ADMIN_PACKS = (*packs.CURRICULUM_PACKS, *packs.PHASE1_PACKS)
DEFAULT_PER_PAGE = 50


# ------------------------------------------------------------------ themes


def default_themes(puzzle: dict) -> list[str]:
    track = puzzle.get("track")
    if track and track in PART1_TRACK_BY_KEY:
        return list(PART1_TRACK_BY_KEY[track].themes)
    return [t for t in (puzzle.get("themes") or []) if t not in GENERIC_THEMES][:4]


def theme_filter(puzzle: dict, raw: str) -> list[str]:
    raw = (raw or "").strip()
    if raw.lower() == "any":
        return []
    if raw:
        return [t for t in raw.replace(",", " ").split() if t]
    return default_themes(puzzle)


# --------------------------------------------------------------- listing


def _sort_key(pack: str, entry: dict, track: str | None) -> tuple:
    if pack == packs.P2_1 and track:
        return (entry.get("track_index", 0),)
    if pack in packs.SET_PACKS:
        return (entry.get("set_index", 0), entry.get("set_position", 0))
    return (entry.get(packs.ORDER_FIELD[pack], 0),)


def _matches_status(status: str, *, state: dict | None, pending: bool, swapped: bool) -> bool:
    solved = bool(state and state["status"] == "solved")
    if status == "pending":
        return pending
    if status == "swapped":
        return swapped
    if status == "solved":
        return solved
    if status == "unsolved":
        return not solved
    if status == "mistakes":
        return bool(state and state["times_failed"] and state["recovery_count"] < 2)
    return True


def _haystack(entry: dict, slot_id: str) -> str:
    return " ".join(
        [
            entry["id"],
            slot_id,
            entry.get("fen", ""),
            entry.get("start_fen", ""),
            entry.get("track", ""),
            " ".join(entry.get("themes") or []),
            str(entry["rating"]),
        ]
    ).lower()


def list_puzzles(
    *,
    pack: str | None,
    track: str | None,
    status: str,
    query: str,
    rating_min: int | None,
    rating_max: int | None,
    page: int,
    per_page: int,
) -> dict:
    """Filtered, sorted and paged catalogue rows plus pagination context."""
    if track and pack != packs.P2_1:
        track = None
    states = progress.all_states()
    pending_ids = admin_state.pending_ids()
    needle = query.strip().lower()

    rows: list[dict] = []
    for key in ADMIN_PACKS:
        if pack and key != pack:
            continue
        for entry in store.entries(key):
            if track and entry.get("track") != track:
                continue
            if rating_min is not None and entry["rating"] < rating_min:
                continue
            if rating_max is not None and entry["rating"] > rating_max:
                continue
            slot_id = entry.get("slot_id", entry["id"])
            pending = slot_id in pending_ids or entry["id"] in pending_ids
            swapped = bool(entry.get("swapped_from"))
            state = states.get(entry["id"])
            if not _matches_status(status, state=state, pending=pending, swapped=swapped):
                continue
            if needle and needle not in _haystack(entry, slot_id):
                continue
            rows.append(
                {
                    "pack": key,
                    "entry": entry,
                    "state": state,
                    "pending": pending,
                    "swapped": swapped,
                    "slot_id": slot_id,
                    "sort_key": _sort_key(key, entry, track),
                }
            )

    rows.sort(key=lambda r: (r["pack"], r["sort_key"]))
    total = len(rows)
    pages = max(1, math.ceil(total / max(1, per_page)))
    page = min(max(1, page), pages)
    params = {
        "pack": pack,
        "track": track,
        "status": status if status != "all" else None,
        "q": query or None,
        "rating_min": rating_min,
        "rating_max": rating_max,
        "per_page": per_page if per_page != DEFAULT_PER_PAGE else None,
    }
    return {
        "rows": rows[(page - 1) * per_page : page * per_page],
        "total": total,
        "page": page,
        "pages": pages,
        "track": track,
        "base_query": urlencode({k: v for k, v in params.items() if v not in (None, "")}),
    }


# ----------------------------------------------------------- puzzle detail


def board_svg(fen: str, size: int, coordinates: bool) -> str:
    return chess.svg.board(chess.Board(fen), size=size, coordinates=coordinates)


def build_steps(puzzle: dict, size: int = 380) -> list[dict]:
    """Each position of the solution line with its board SVG and analysis links."""
    board = chess.Board(puzzle["start_fen"])
    steps = [
        {
            "index": 0,
            "uci": None,
            "san": None,
            "fen": board.fen(),
            "svg": board_svg(board.fen(), size, True),
        }
    ]
    for i, uci in enumerate(puzzle["moves"][1:], start=1):
        move = chess.Move.from_uci(uci)
        san = board.san(move)
        board.push(move)
        steps.append(
            {
                "index": i,
                "uci": uci,
                "san": san,
                "fen": board.fen(),
                "svg": board_svg(board.fen(), size, True),
            }
        )
    for step in steps:
        step["analysis"] = game.analysis_links(puzzle, step["index"])
    return steps


def step_payload(steps: list[dict]) -> list[dict]:
    """The subset of ``build_steps`` the admin page's JavaScript reads."""
    return [
        {
            "index": s["index"],
            "uci": s["uci"],
            "san": s["san"],
            "fen": s["analysis"]["fen"],
            "pgn": s["analysis"]["pgn"],
            "lichess_position": s["analysis"]["lichess_position"],
            "lichess_pgn": s["analysis"]["lichess_pgn"],
            "chesscom": s["analysis"]["chesscom"],
        }
        for s in steps
    ]


def search_candidates(
    display: dict,
    *,
    window: int,
    theme: str,
    min_popularity: int,
    min_moves: int = 1,
    limit: int = 12,
) -> tuple[list[dict], list[str]]:
    """Replacement candidates near ``display``, annotated for the admin UI."""
    themes = theme_filter(display, theme)
    found = candidates.search(
        rating=display["rating"],
        window=window,
        themes=themes,
        exclude_ids=store.all_ids(),
        limit=limit,
        min_popularity=min_popularity,
        min_solver_moves=min_moves,
    )
    for item in found:
        item["delta"] = item["rating"] - display["rating"]
        item["shared"] = sorted(set(item["themes"]) & set(display.get("themes") or []))
        item["solver_count"] = len(item["solver_moves"])
    return found, themes


def candidate_rows(
    display: dict,
    *,
    window: int,
    theme: str,
    min_popularity: int,
    min_moves: int = 1,
    limit: int = 12,
) -> tuple[list[dict], list[str]]:
    """``search_candidates`` plus a board thumbnail for the detail page."""
    found, themes = search_candidates(
        display,
        window=window,
        theme=theme,
        min_popularity=min_popularity,
        min_moves=min_moves,
        limit=limit,
    )
    for item in found:
        item["svg"] = board_svg(item["start_fen"], 150, False)
    return found, themes
