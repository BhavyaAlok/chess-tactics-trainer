"""Shared chess parsing and tactical annotation helpers."""
from __future__ import annotations

from collections.abc import Sequence

import chess

PIECE_VALUES = {
    chess.PAWN: 1,
    chess.KNIGHT: 3,
    chess.BISHOP: 3,
    chess.ROOK: 5,
    chess.QUEEN: 9,
    chess.KING: 100,
}


def parse_move_tokens(board: chess.Board, raw_moves: str | Sequence[str]) -> list[str]:
    """Parse UCI or SAN move tokens against ``board`` and return canonical UCI strings."""
    if isinstance(raw_moves, str):
        tokens = raw_moves.replace(",", " ").split()
    else:
        tokens = [str(t).strip() for t in raw_moves if str(t).strip()]

    probe = board.copy()
    out: list[str] = []
    for token in tokens:
        try:
            move = probe.parse_uci(token)
        except ValueError:
            try:
                move = probe.parse_san(token)
            except ValueError as exc:
                raise ValueError(f"Illegal or unknown move: {token}") from exc
        out.append(move.uci())
        probe.push(move)
    return out


def compute_tactical_annotations(
    start_fen: str,
    moves: Sequence[str],
    *,
    moves_start_index: int = 1,
) -> dict:
    """Compute move + attack arrows, square markers, and SAN explanation for a line."""
    line = list(moves[moves_start_index:])
    board = chess.Board(start_fen)
    san_line: list[str] = []
    for uci in line:
        move = chess.Move.from_uci(uci)
        san_line.append(board.san(move))
        board.push(move)

    first_board = chess.Board(start_fen)
    first_move = chess.Move.from_uci(line[0])
    from_sq = chess.square_name(first_move.from_square)
    to_sq = chess.square_name(first_move.to_square)
    first_san = first_board.san(first_move)
    first_board.push(first_move)

    arrows = [{"from": from_sq, "to": to_sq, "kind": "success"}]
    markers = [{"sq": from_sq, "kind": "framePrimary"}]

    enemy = first_board.turn
    targets: list[tuple[int, int, str]] = []
    for sq in first_board.attacks(first_move.to_square):
        piece = first_board.piece_at(sq)
        if piece is None or piece.color != enemy:
            continue
        val = PIECE_VALUES.get(piece.piece_type, 1)
        undefended = 1 if not first_board.is_attacked_by(enemy, sq) else 0
        targets.append((val + undefended * 2, sq, chess.square_name(sq)))
    targets.sort(reverse=True)
    for _, _, sq_name in targets[:2]:
        arrows.append({"from": to_sq, "to": sq_name, "kind": "danger"})
        markers.append({"sq": sq_name, "kind": "frameDanger"})

    return {
        "arrows": arrows,
        "markers": markers,
        "first_san": first_san,
        "san_line": san_line,
        "explanation": f"Solution: {' '.join(san_line)}",
    }
