"""Parse and validate Lichess puzzle CSV/Parquet rows."""
from __future__ import annotations

import chess

from .models import Puzzle

PIECE_VALUES = {
    chess.PAWN: 1,
    chess.KNIGHT: 3,
    chess.BISHOP: 3,
    chess.ROOK: 5,
    chess.QUEEN: 9,
    chess.KING: 0,
}

WHITE_SAC_TARGETS = {"f7", "g7", "h7"}
BLACK_SAC_TARGETS = {"f2", "g2", "h2"}


def normalize_fen(fen: str) -> str:
    """Ignore move clocks when deciding whether two puzzles are the same position."""
    return " ".join(fen.split()[:4])


def detect_sacrifice(board: chess.Board, uci: str) -> tuple[str, ...]:
    """Return a target square if the first solver move is a piece-for-pawn sac
    on f7/g7/h7 (White) or f2/g2/h2 (Black)."""
    try:
        move = chess.Move.from_uci(uci)
    except ValueError:
        return ()
    if move not in board.legal_moves:
        return ()
    piece = board.piece_at(move.from_square)
    captured = board.piece_at(move.to_square)
    if piece is None or captured is None:
        return ()
    if captured.piece_type != chess.PAWN:
        return ()
    if piece.piece_type not in (
        chess.KNIGHT,
        chess.BISHOP,
        chess.ROOK,
        chess.QUEEN,
    ):
        return ()
    target = chess.square_name(move.to_square)
    targets = WHITE_SAC_TARGETS if board.turn == chess.WHITE else BLACK_SAC_TARGETS
    if target in targets:
        return (target,)
    return ()


def parse_puzzle(row: dict[str, str]) -> Puzzle | None:
    """Parse one row. Returns None for malformed or illegal puzzles.

    Lichess `Moves` starts with the opponent's setup move; the solver then
    alternates moves with the opponent. So `moves[1::2]` are the solver's moves
    and `moves[2::2]` are the opponent's replies.
    """
    try:
        puzzle_id = row["PuzzleId"].strip()
        fen = row["FEN"].strip()
        moves_raw = row["Moves"].strip().split()
        rating = int(row["Rating"])
        rd = int(row["RatingDeviation"])
        popularity = int(row["Popularity"])
        plays = int(row["NbPlays"])
        themes = frozenset(row["Themes"].split())
        game_url = (row.get("GameUrl") or "").strip()
        opening_tags = tuple((row.get("OpeningTags") or "").split())
        daily_date = (row.get("DailyDate") or "").strip()
        if not puzzle_id or not fen or len(moves_raw) < 2 or len(moves_raw) % 2:
            return None

        board = chess.Board(fen)
        first = chess.Move.from_uci(moves_raw[0])
        if first not in board.legal_moves:
            return None
        board.push(first)
        start_fen = board.fen()

        replay = board.copy()
        for uci in moves_raw[1:]:
            move = chess.Move.from_uci(uci)
            if move not in replay.legal_moves:
                return None
            replay.push(move)

        solver_moves = tuple(moves_raw[1::2])
        sac_squares = detect_sacrifice(board, solver_moves[0])

        return Puzzle(
            id=puzzle_id,
            fen=fen,
            moves=tuple(moves_raw),
            rating=rating,
            rd=rd,
            popularity=popularity,
            plays=plays,
            themes=themes,
            game_url=game_url,
            opening_tags=opening_tags,
            daily_date=daily_date,
            start_fen=start_fen,
            solver_moves=solver_moves,
            norm_fen=normalize_fen(start_fen),
            sac_squares=sac_squares,
            ends_in_stalemate=replay.is_stalemate(),
            ends_in_draw=(
                replay.is_stalemate()
                or replay.is_insufficient_material()
                or replay.is_seventyfive_moves()
                or replay.is_fivefold_repetition()
            ),
        )
    except Exception:
        return None
