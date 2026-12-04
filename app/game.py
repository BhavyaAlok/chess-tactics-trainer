"""Server-side puzzle rules: legal-move checks, opponent replies, hints."""
from __future__ import annotations

from urllib.parse import quote

import chess
import chess.pgn

from . import admin_state

MATE_THEME_PREFIX = "mateIn"
DRAW_THEMES = {"defensiveMove", "equality"}


def _position_after(puzzle: dict, ply: int) -> chess.Board:
    """Position after ``ply`` half-moves from the puzzle start position."""
    if ply < 0 or 1 + ply > len(puzzle["moves"]):
        raise ValueError("ply past the end of the solution")
    board = chess.Board(puzzle["start_fen"])
    for uci in puzzle["moves"][1 : 1 + ply]:
        board.push(chess.Move.from_uci(uci))
    return board


def _board_at(puzzle: dict, ply: int) -> chess.Board:
    if ply < 0 or ply % 2:
        raise ValueError("ply must be a non-negative even number")
    return _position_after(puzzle, ply)


def _orientation(fen: str) -> str:
    return "w" if chess.Board(fen).turn == chess.WHITE else "b"


def mate_in(themes) -> int | None:
    values = [
        int(t[len(MATE_THEME_PREFIX) :])
        for t in themes
        if t.startswith(MATE_THEME_PREFIX) and t[len(MATE_THEME_PREFIX) :].isdigit()
    ]
    return min(values) if values else None


def public_puzzle(puzzle: dict, *, reveal: bool = False) -> dict:
    pack = puzzle["pack"]
    themes = sorted(puzzle.get("themes") or [])
    show_themes = pack in ("p1", "p0_tagged", "pre") or reveal
    show_rating = pack not in ("p3", "p0_mixed") or reveal
    note = admin_state.get_note(puzzle["id"])
    data = {
        "id": puzzle["id"],
        "pack": pack,
        "start_fen": puzzle["start_fen"],
        "orientation": _orientation(puzzle["start_fen"]),
        "rating": puzzle["rating"] if show_rating else None,
        "themes": themes if show_themes else None,
        "track": puzzle.get("track"),
        "subtheme": puzzle.get("subtheme"),
        "track_index": puzzle.get("track_index"),
        "curriculum_index": puzzle.get("curriculum_index"),
        "ladder_index": puzzle.get("ladder_index"),
        "deck_index": puzzle.get("deck_index"),
        "set_index": puzzle.get("set_index"),
        "set_position": puzzle.get("set_position"),
        "pre_index": puzzle.get("pre_index"),
        "solver_moves": len(puzzle.get("solver_moves") or []),
        "mate_in": mate_in(themes) if show_themes else None,
        "game_url": (puzzle.get("game_url") or "") if (show_themes or reveal) else "",
        "note_before": note["before"],
        "note_after": note["after"] if reveal else "",
        "source": "lichess",
    }
    return data


def validate_move(puzzle: dict, uci: str, ply: int) -> dict:
    """Check a solver move against the stored line.

    Any legal checkmate is accepted (a faster mate is still a solve). Other
    moves must match the Lichess solution exactly.
    """
    board = _board_at(puzzle, ply)
    moves = puzzle["moves"]
    expected_uci = moves[1 + ply]
    try:
        move = chess.Move.from_uci(uci)
    except ValueError:
        return {"correct": False, "legal": False, "reason": "invalid"}
    if move not in board.legal_moves:
        return {"correct": False, "legal": False, "reason": "illegal"}

    san = board.san(move)
    expected = chess.Move.from_uci(expected_uci)
    board.push(move)
    mate = board.is_checkmate()
    is_expected = move == expected
    if not is_expected and not mate:
        return {
            "correct": False,
            "legal": True,
            "reason": "wrong",
            "san": san,
            "check": board.is_check(),
        }

    fen_after = board.fen()
    check_after = board.is_check()
    reply = None
    next_ply = ply + 1
    solved = mate or (1 + next_ply >= len(moves))
    if not mate and not solved:
        reply_uci = moves[1 + next_ply]
        reply_move = chess.Move.from_uci(reply_uci)
        if reply_move not in board.legal_moves:
            raise ValueError("stored reply is illegal")
        reply_san = board.san(reply_move)
        board.push(reply_move)
        reply = {"uci": reply_uci, "san": reply_san, "fen": board.fen()}
        next_ply += 1

    return {
        "correct": True,
        "legal": True,
        "san": san,
        "fen_after": fen_after,
        "reply": reply,
        "next_ply": next_ply,
        "solved": solved,
        "mate": mate,
        "check": check_after,
        "alternative": not is_expected,
    }


def hint(puzzle: dict, ply: int) -> dict:
    board = _board_at(puzzle, ply)
    uci = puzzle["moves"][1 + ply]
    move = chess.Move.from_uci(uci)
    if move not in board.legal_moves:
        raise ValueError("stored hint move is illegal")
    return {
        "from": chess.square_name(move.from_square),
        "to": chess.square_name(move.to_square),
        "promotion": chess.piece_symbol(move.promotion) if move.promotion else None,
        "san": board.san(move),
    }


def solution(puzzle: dict, ply: int) -> list[dict]:
    """Remaining canonical plies, with the FEN after each half-move."""
    board = _board_at(puzzle, ply)
    out = []
    for uci in puzzle["moves"][1 + ply :]:
        move = chess.Move.from_uci(uci)
        if move not in board.legal_moves:
            raise ValueError("stored solution move is illegal")
        board.push(move)
        out.append({"uci": uci, "fen": board.fen()})
    return out


def analysis_links(puzzle: dict, ply: int) -> dict:
    """External analysis-board links for the position after ``ply``.

    Only moves already played are included, never future solution moves. The
    links are opened by the browser; the app itself makes no network requests.
    """
    board = _position_after(puzzle, ply)
    fen = board.fen()

    game = chess.pgn.Game()
    game.headers["Event"] = "Chess Tactics"
    game.headers["Site"] = "Offline trainer"
    game.setup(puzzle["start_fen"])
    node = game
    for uci in puzzle["moves"][1 : 1 + ply]:
        node = node.add_variation(chess.Move.from_uci(uci))
    pgn = str(game)

    return {
        "ply": ply,
        "fen": fen,
        "pgn": pgn,
        "lichess_position": "https://lichess.org/analysis/"
        + fen.replace(" ", "_"),
        "lichess_pgn": "https://lichess.org/analysis/pgn/"
        + quote(pgn, safe=""),
        "chesscom": "https://www.chess.com/analysis?fen="
        + quote(fen, safe=""),
    }
