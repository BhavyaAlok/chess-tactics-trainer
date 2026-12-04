"""Validate and build user-authored (FEN + line) puzzles for Admin Mode."""
from __future__ import annotations

import uuid

import chess

from tactics.chess_utils import parse_move_tokens
from tactics.config import MAX_ANY_SOLVER_MOVES, MAX_RATING, MIN_RATING

MAX_CUSTOM_THEMES = 12


def parse_custom_line(fen: str, moves_raw: str) -> tuple[str, list[str], list[str]]:
    """Return ``(fen, full_line, solver_moves)`` or raise ``ValueError``."""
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


def parse_themes(raw: str) -> list[str]:
    themes: list[str] = []
    for token in (raw or "").replace(",", " ").split():
        theme = "".join(ch for ch in token if ch.isalnum() or ch in "_-")
        if theme and theme not in themes:
            themes.append(theme)
    return themes[:MAX_CUSTOM_THEMES] or ["custom"]


def build_custom_puzzle(
    *, fen_raw: str, moves_raw: str, rating: int | None, themes_raw: str
) -> dict:
    fen, line, solver_moves = parse_custom_line(fen_raw, moves_raw)
    try:
        value = int(rating)
    except (TypeError, ValueError) as exc:
        raise ValueError("Rating must be a whole number.") from exc
    return {
        "id": "custom_" + uuid.uuid4().hex[:10],
        "fen": fen,
        "start_fen": fen,
        "moves": [""] + line,
        "solver_moves": solver_moves,
        "rating": max(MIN_RATING, min(MAX_RATING, value)),
        "rd": 50,
        "popularity": 0,
        "plays": 0,
        "themes": parse_themes(themes_raw),
        "game_url": "",
        "opening_tags": [],
        "custom": True,
    }
