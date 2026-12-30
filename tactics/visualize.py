"""Pack-independent helpers for verified visualization histories."""
import json
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

import chess


def fetch_games_ndjson(game_ids: list[str], *, batch_size: int = 200, log: bool = False) -> dict[str, dict]:
    """Fetch Lichess game NDJSON exports by ID in batches."""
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
            if log:
                print(f"WARN: Lichess export batch {i // batch_size + 1} failed: HTTP {exc.code}")
            continue
        for line in raw.splitlines():
            if line.strip():
                g = json.loads(line)
                games[g["id"]] = g
        if log:
            print(f"Fetched {len(games)} / {len(unique)} games")
    return games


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
