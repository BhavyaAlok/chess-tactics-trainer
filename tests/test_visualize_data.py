import json

import chess

from app.services.views import visualize_deck
from tactics.config import ROOT


def test_visualize_histories():
    chapters = json.loads((ROOT / "data/packs/phase1_learn.json").read_text(encoding="utf-8"))["chapters"]
    examples = [e for chapter in chapters for e in chapter["examples"]]
    deck = visualize_deck()
    assert len(deck) == len({e["id"] for e in deck}) == 65
    for entry, puzzle in zip(deck, examples, strict=True):
        assert entry["id"] == puzzle["id"]
        assert len(entry["moves"]) == 6
        board = chess.Board(entry["fen"])
        for move in entry["moves"][:-1]:
            board.push_uci(move)
        assert board.fen() == chess.Board(puzzle["fen"]).fen()
        assert entry["moves"][-1] == puzzle["moves"][0]
        board.push_uci(entry["moves"][-1])
        assert board.fen() == chess.Board(puzzle["start_fen"]).fen()
        for move in entry["solution"]:
            board.push_uci(move)


def test_visualize_switch(client, monkeypatch):
    monkeypatch.setenv("CTART_FEATURES", "visualize=off")
    assert client.get("/visualize").status_code == 404
    assert 'href="/visualize"' not in client.get("/").text
    monkeypatch.setenv("CTART_FEATURES", "visualize")
    assert 'href="/visualize"' in client.get("/").text
    assert 'id="examples"' in client.get("/visualize").text
