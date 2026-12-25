"""Pack-independent helpers for verified visualization histories."""
from urllib.parse import urlsplit

import chess


def reference(puzzle):
    url = urlsplit(puzzle["game_url"])
    return url.path.split("/")[1], int(url.fragment)


def extract_history(puzzle, game, plies: int = 6):
    game_id, ply = reference(puzzle)
    moves = game["moves"].split()
    if plies < 0 or game["id"] != game_id or not plies <= ply <= len(moves):
        raise ValueError(f"Missing {plies}-ply history for {game_id} (ply={ply}, len={len(moves)})")
    if plies == 0:
        return {"fen": puzzle["start_fen"], "moves": []}
    board = chess.Board(game.get("initialFen", chess.STARTING_FEN))
    for san in moves[:ply - plies]:
        board.push_san(san)
    start = board.fen()
    line = [board.push_san(san).uci() for san in moves[ply - plies:ply - 1]]
    if board.fen() != chess.Board(puzzle["fen"]).fen():
        raise ValueError(f"Wrong setup position for {game_id}: {board.fen()} vs {puzzle['fen']}")
    line.append(board.push_san(moves[ply - 1]).uci())
    if line[-1] != puzzle["moves"][0] or board.fen() != chess.Board(puzzle["start_fen"]).fen():
        raise ValueError(f"Wrong tactic position for {game_id}")
    return {"fen": start, "moves": line}


def exercise(puzzle: dict, history: dict) -> dict:
    """Combine a verified lead-in and the puzzle continuation without repeating setup."""
    if history["moves"] and history["moves"][-1] != puzzle["moves"][0]:
        raise ValueError(f"History does not match setup for {puzzle['id']}")
    return {
        "id": puzzle["id"],
        "fen": history["fen"],
        "moves": history["moves"],
        "solution": puzzle["moves"][1:],
    }
