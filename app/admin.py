"""Admin Mode: browse every puzzle, swap in similar-rated replacements, and
flag puzzles for later. All edits land in ``data/admin.json``; pack JSON is
never modified.
"""
from __future__ import annotations

import math
import uuid
from urllib.parse import urlencode

import chess
import chess.svg
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

from tactics.chess_utils import parse_move_tokens
from tactics.config import (
    MAX_ANY_SOLVER_MOVES,
    MAX_RATING,
    MIN_RATING,
    PART1_TRACK_BY_KEY,
)
from tactics.lichess import normalize_fen

from . import admin_state, candidates, db, game
from .data import store
from .templating import render

router = APIRouter()

GENERIC_THEMES = {
    "advantage",
    "attacking",
    "beginner",
    "crushing",
    "daily",
    "endgame",
    "equal",
    "equality",
    "intermediate",
    "long",
    "master",
    "mate",
    "middlegame",
    "oneMove",
    "opening",
    "puzzle",
    "short",
    "veryLong",
}


def _render(request: Request, name: str, **context):
    return render(request, name, active="admin", **context)


def _default_themes(puzzle: dict) -> list[str]:
    track = puzzle.get("track")
    if track and track in PART1_TRACK_BY_KEY:
        return list(PART1_TRACK_BY_KEY[track].themes)
    return [
        t for t in (puzzle.get("themes") or []) if t not in GENERIC_THEMES
    ][:4]


def _theme_filter(puzzle: dict, raw: str) -> list[str]:
    raw = (raw or "").strip()
    if raw.lower() == "any":
        return []
    if raw:
        return [t for t in raw.replace(",", " ").split() if t]
    return _default_themes(puzzle)


def _board_svg(fen: str, size: int, coordinates: bool) -> str:
    return chess.svg.board(
        chess.Board(fen), size=size, coordinates=coordinates
    )


def _parse_custom_line(fen: str, moves_raw: str) -> tuple[str, list[str], list[str]]:
    fen = " ".join((fen or "").split())
    try:
        board = chess.Board(fen)
    except ValueError as exc:
        raise ValueError("That FEN is not a valid chess position.") from exc
    if not board.is_valid():
        raise ValueError("That FEN is not a legal position (check kings and pawns).")

    line = parse_move_tokens(board, moves_raw)
    if not line:
        raise ValueError("Enter at least one solution move.")
    if len(line) % 2 == 0:
        raise ValueError(
            "End the line with the solver's move; opponent replies go between "
            "solver moves (e.g. e2e4 e7e5 g1f3)."
        )
    solver_moves = line[0::2]
    if len(solver_moves) > MAX_ANY_SOLVER_MOVES:
        raise ValueError(
            f"Custom puzzles are limited to {MAX_ANY_SOLVER_MOVES} solver moves."
        )
    return fen, line, solver_moves


def _custom_puzzle(
    *,
    fen_raw: str,
    moves_raw: str,
    rating: int | None,
    themes_raw: str,
) -> dict:
    fen, line, solver_moves = _parse_custom_line(fen_raw, moves_raw)
    try:
        value = int(rating)
    except (TypeError, ValueError) as exc:
        raise ValueError("Rating must be a whole number.") from exc
    value = max(MIN_RATING, min(MAX_RATING, value))

    themes: list[str] = []
    for token in (themes_raw or "").replace(",", " ").split():
        theme = "".join(ch for ch in token if ch.isalnum() or ch in "_-")
        if theme and theme not in themes:
            themes.append(theme)
    themes = themes[:12] or ["custom"]

    return {
        "id": "custom_" + uuid.uuid4().hex[:10],
        "fen": fen,
        "start_fen": fen,
        "moves": [""] + line,
        "solver_moves": solver_moves,
        "rating": value,
        "rd": 50,
        "popularity": 0,
        "plays": 0,
        "themes": themes,
        "game_url": "",
        "opening_tags": [],
        "custom": True,
    }


def _steps(puzzle: dict, size: int = 380) -> list[dict]:
    board = chess.Board(puzzle["start_fen"])
    steps = [
        {
            "index": 0,
            "uci": None,
            "san": None,
            "fen": board.fen(),
            "svg": _board_svg(board.fen(), size, True),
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
                "svg": _board_svg(board.fen(), size, True),
            }
        )
    for step in steps:
        step["analysis"] = game.analysis_links(puzzle, step["index"])
    return steps


def _candidate_rows(
    display: dict,
    *,
    window: int,
    theme: str,
    min_popularity: int,
    min_moves: int = 1,
    limit: int = 12,
) -> tuple[list[dict], list[str]]:
    themes = _theme_filter(display, theme)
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
        item["svg"] = _board_svg(item["start_fen"], 150, False)
    return found, themes


def _swap_map() -> dict[str, dict[str, str]]:
    return admin_state.all_swaps()


def _resolved_or_404(puzzle_id: str) -> tuple[str, dict | None, dict]:
    resolved = store.resolve(puzzle_id)
    if resolved is None:
        raise HTTPException(404, "unknown puzzle")
    return resolved


@router.get("/admin", response_class=HTMLResponse)
def admin_home(request: Request):
    total = sum(len(store.entries(p)) for p in ("p1", "p2", "p3") if p in store.packs)
    swaps = _swap_map()
    swapped = sum(len(m) for m in swaps.values())
    pending = admin_state.pending_ids()
    audit = list(reversed(admin_state.snapshot()["audit"][-24:]))
    return _render(
        request,
        "admin.html",
        total=total,
        swapped=swapped,
        pending_count=len(pending),
        candidate_meta=candidates.meta(),
        candidate_available=candidates.available(),
        audit=audit,
        tracks=store.track_labels(),
    )


@router.get("/admin/puzzles", response_class=HTMLResponse)
def admin_puzzles(
    request: Request,
    pack: str | None = None,
    track: str | None = None,
    status: str = "all",
    q: str = "",
    rating_min: int | None = None,
    rating_max: int | None = None,
    page: int = 1,
    per_page: int = 50,
):
    if pack not in (None, "p1", "p2", "p3"):
        raise HTTPException(404, "unknown pack")
    if track and pack != "p1":
        track = None
    states = db.all_states()
    pending = admin_state.pending_ids()
    needle = q.strip().lower()
    rows: list[dict] = []

    for key in ("p1", "p2", "p3"):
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
            is_pending = slot_id in pending or entry["id"] in pending
            is_swapped = bool(entry.get("swapped_from"))
            state = states.get(entry["id"])
            if status == "pending" and not is_pending:
                continue
            if status == "swapped" and not is_swapped:
                continue
            if status == "solved" and not (state and state["solved"]):
                continue
            if status == "unsolved" and state and state["solved"]:
                continue
            if status == "mistakes" and not (
                state and state["wrong"] and not state["solved"]
            ):
                continue
            if needle:
                haystack = " ".join(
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
                if needle not in haystack:
                    continue
            if key == "p1":
                sort_key = (
                    (entry.get("track_index", 0),)
                    if track
                    else (entry.get("curriculum_index", 0),)
                )
            elif key == "p2":
                sort_key = (entry.get("ladder_index", 0),)
            else:
                sort_key = (entry.get("deck_index", 0),)
            rows.append(
                {
                    "pack": key,
                    "entry": entry,
                    "state": state,
                    "pending": is_pending,
                    "swapped": is_swapped,
                    "slot_id": slot_id,
                    "sort_key": sort_key,
                }
            )

    rows.sort(key=lambda r: (r["pack"], r["sort_key"]))
    total = len(rows)
    pages = max(1, math.ceil(total / max(1, per_page)))
    page = min(max(1, page), pages)
    visible = rows[(page - 1) * per_page : page * per_page]

    params = {
        k: v
        for k, v in {
            "pack": pack,
            "track": track,
            "status": status if status != "all" else None,
            "q": q or None,
            "rating_min": rating_min,
            "rating_max": rating_max,
            "per_page": per_page if per_page != 50 else None,
        }.items()
        if v not in (None, "")
    }
    base_query = urlencode(params)
    return _render(
        request,
        "admin_puzzles.html",
        rows=visible,
        total=total,
        page=page,
        pages=pages,
        per_page=per_page,
        pack=pack,
        track=track,
        status=status,
        q=q,
        rating_min=rating_min,
        rating_max=rating_max,
        base_query=base_query,
        tracks=store.track_labels(),
        candidate_available=candidates.available(),
    )


@router.get("/admin/puzzle/{puzzle_id}", response_class=HTMLResponse)
def admin_puzzle(
    request: Request,
    puzzle_id: str,
    window: int = 60,
    theme: str = "",
    pop: int = 50,
    min_moves: int = 1,
):
    pack, effective, original = _resolved_or_404(puzzle_id)
    display = effective or original
    swapped_out = effective is None
    slot_id = display.get("slot_id", display["id"])
    steps = _steps(display)
    step_data = [
        {
            "index": step["index"],
            "uci": step["uci"],
            "san": step["san"],
            "fen": step["analysis"]["fen"],
            "pgn": step["analysis"]["pgn"],
            "lichess_position": step["analysis"]["lichess_position"],
            "lichess_pgn": step["analysis"]["lichess_pgn"],
            "chesscom": step["analysis"]["chesscom"],
        }
        for step in steps
    ]
    candidate_rows, chosen_themes = _candidate_rows(
        display,
        window=window,
        theme=theme,
        min_popularity=pop,
        min_moves=min_moves,
        limit=12,
    )
    swap_map = _swap_map().get(pack, {})
    return _render(
        request,
        "admin_puzzle.html",
        pack=pack,
        puzzle=display,
        effective=effective,
        original=original,
        swapped_out=swapped_out,
        slot_id=slot_id,
        steps=steps,
        step_data=step_data,
        candidates=candidate_rows,
        chosen_themes=chosen_themes,
        window=window,
        theme=theme,
        pop=pop,
        min_moves=min_moves,
        pending=admin_state.is_pending(slot_id),
        can_restore=slot_id in swap_map,
        note=admin_state.get_note(display["id"]),
        candidate_available=candidates.available(),
        candidate_meta=candidates.meta(),
    )


class SwapIn(BaseModel):
    puzzle_id: str
    new_id: str


@router.post("/api/admin/swap")
def admin_swap(body: SwapIn):
    pack, effective, original = _resolved_or_404(body.puzzle_id)
    replacement = admin_state.get_custom(body.new_id) or candidates.get(body.new_id)
    if replacement is None:
        raise HTTPException(404, "unknown replacement puzzle")
    slot_id = original["id"]
    current_id = (effective or {}).get("id") or _swap_map().get(pack, {}).get(
        slot_id
    )
    if body.new_id == current_id:
        return {"ok": True, "redirect": f"/admin/puzzle/{slot_id}"}
    if body.new_id in store.all_ids():
        raise HTTPException(409, "that puzzle is already in the packs")
    if body.new_id == slot_id:
        admin_state.remove_swap(pack, slot_id)
    else:
        admin_state.apply_swap(
            pack,
            slot_id,
            body.new_id,
            old_rating=original["rating"],
            new_rating=replacement["rating"],
        )
    store.load()
    target = slot_id if body.new_id == slot_id else body.new_id
    return {"ok": True, "redirect": f"/admin/puzzle/{target}"}


class CustomIn(BaseModel):
    puzzle_id: str
    fen: str
    moves: str
    rating: int | None = None
    themes: str = ""


@router.post("/api/admin/custom")
def admin_custom(body: CustomIn):
    pack, effective, original = _resolved_or_404(body.puzzle_id)
    slot_id = original["id"]
    try:
        puzzle = _custom_puzzle(
            fen_raw=body.fen,
            moves_raw=body.moves,
            rating=body.rating if body.rating is not None else original["rating"],
            themes_raw=body.themes,
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc

    normalised = normalize_fen(puzzle["start_fen"])
    for key in store.packs:
        for entry in store.entries(key):
            if entry.get("slot_id", entry["id"]) == slot_id:
                continue
            if normalize_fen(entry["start_fen"]) == normalised:
                raise HTTPException(409, "that position is already in the packs")

    admin_state.put_custom(puzzle)
    admin_state.apply_swap(
        pack,
        slot_id,
        puzzle["id"],
        old_rating=original["rating"],
        new_rating=puzzle["rating"],
    )
    store.load()
    return {"ok": True, "redirect": f"/admin/puzzle/{puzzle['id']}"}


class RestoreIn(BaseModel):
    puzzle_id: str


@router.post("/api/admin/restore")
def admin_restore(body: RestoreIn):
    pack, effective, original = _resolved_or_404(body.puzzle_id)
    removed = admin_state.remove_swap(pack, original["id"])
    store.load()
    return {
        "ok": True,
        "removed": removed,
        "redirect": f"/admin/puzzle/{original['id']}",
    }


class PendingIn(BaseModel):
    puzzle_id: str
    pending: bool


@router.post("/api/admin/pending")
def admin_pending(body: PendingIn):
    pack, effective, original = _resolved_or_404(body.puzzle_id)
    slot_id = original["id"]
    admin_state.set_pending(slot_id, body.pending)
    return {"ok": True, "puzzle_id": slot_id, "pending": body.pending}


class NoteIn(BaseModel):
    puzzle_id: str
    before: str = ""
    after: str = ""


@router.post("/api/admin/note")
def admin_note(body: NoteIn):
    pack, effective, original = _resolved_or_404(body.puzzle_id)
    display = effective or original
    saved = admin_state.set_note(display["id"], body.before, body.after)
    return {"ok": True, "puzzle_id": display["id"], "note": saved}


@router.get("/api/admin/candidates")
def admin_candidates(
    puzzle_id: str,
    window: int = 60,
    theme: str = "",
    pop: int = 50,
    min_moves: int = 1,
    limit: int = 20,
):
    pack, effective, original = _resolved_or_404(puzzle_id)
    display = effective or original
    themes = _theme_filter(display, theme)
    found = candidates.search(
        rating=display["rating"],
        window=window,
        themes=themes,
        exclude_ids=store.all_ids(),
        limit=max(1, min(limit, 60)),
        min_popularity=pop,
        min_solver_moves=min_moves,
    )
    items = []
    for item in found:
        item = {k: v for k, v in item.items() if k != "svg"}
        item["delta"] = item["rating"] - display["rating"]
        item["shared"] = sorted(
            set(item["themes"]) & set(display.get("themes") or [])
        )
        item["solver_count"] = len(item["solver_moves"])
        items.append(item)
    return {
        "puzzle_id": display["id"],
        "rating": display["rating"],
        "themes": themes,
        "count": len(items),
        "items": items,
        "pool": candidates.meta(),
    }


@router.get("/api/admin/state")
def admin_state_api():
    return {
        "swaps": admin_state.all_swaps(),
        "pending": sorted(admin_state.pending_ids()),
        "audit": admin_state.snapshot()["audit"][-100:],
        "pool": candidates.meta(),
    }
