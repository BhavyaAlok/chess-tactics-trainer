import json

import chess

from app.domain import packs
from app.services.views import visualize_bundle, visualize_deck
from tactics.config import (
    PACK_FILES,
    PHASE1_LEARN_FILE,
    PHASE1_PACK_FILES,
    PREALIGNMENT_PACK_FILE,
    PV_0_FILE,
    PV_0_PLIES,
    PV_0_TRACKS,
    PV_1_BANDS,
    PV_1_FILE,
    PV_1_PLIES,
    PV_1_SET_SIZE,
    PV_1_SETS_PER_BAND,
    PV_HISTORIES_FILE,
    ROOT,
)
from tactics.lichess import normalize_fen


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


def test_phase_v_packs_and_histories():
    assert not packs.is_rated(packs.PV_0)
    assert not packs.is_rated(packs.PV_1)
    assert packs.shows_themes(packs.PV_0)
    assert not packs.shows_themes(packs.PV_1)

    reserved_ids, reserved_fens = set(), set()
    for path in (*PACK_FILES.values(), *PHASE1_PACK_FILES.values(), PREALIGNMENT_PACK_FILE):
        for entry in json.loads(path.read_text(encoding="utf-8"))["puzzles"]:
            reserved_ids.add(entry["id"])
            reserved_fens.add(normalize_fen(entry["start_fen"]))
    for ch in json.loads(PHASE1_LEARN_FILE.read_text(encoding="utf-8"))["chapters"]:
        for ex in ch["examples"]:
            reserved_ids.add(ex["id"])
            reserved_fens.add(normalize_fen(ex["start_fen"]))

    pv0 = json.loads(PV_0_FILE.read_text(encoding="utf-8"))["puzzles"]
    pv1 = json.loads(PV_1_FILE.read_text(encoding="utf-8"))["puzzles"]
    histories = json.loads(PV_HISTORIES_FILE.read_text(encoding="utf-8"))

    assert len(pv0) == len(PV_0_TRACKS) * len(PV_0_PLIES) == 50
    assert len(pv1) == len(PV_1_BANDS) * PV_1_SETS_PER_BAND * PV_1_SET_SIZE == 324
    assert len(histories) == len(pv0) + len(pv1)

    seen_ids, seen_fens = set(), set()
    for entry in pv0:
        assert entry["id"] not in reserved_ids and entry["id"] not in seen_ids
        norm = normalize_fen(entry["start_fen"])
        assert norm not in reserved_fens and norm not in seen_fens
        seen_ids.add(entry["id"])
        seen_fens.add(norm)
        assert 1000 <= entry["rating"] <= 1500
        assert entry["depth"] == PV_0_PLIES[entry["track_index"] - 1]
        hist = histories[entry["id"]]
        assert len(hist["moves"]) == 3
        b = chess.Board(hist["fen"])
        for u in hist["moves"][:-1]:
            b.push_uci(u)
        assert b.fen() == chess.Board(entry["fen"]).fen()
        b.push_uci(hist["moves"][-1])
        assert b.fen() == chess.Board(entry["start_fen"]).fen()

    for tk in PV_0_TRACKS:
        assert [e["depth"] for e in pv0 if e["track"] == tk] == list(PV_0_PLIES)

    for entry in pv1:
        assert entry["id"] not in reserved_ids and entry["id"] not in seen_ids
        norm = normalize_fen(entry["start_fen"])
        assert norm not in reserved_fens and norm not in seen_fens
        seen_ids.add(entry["id"])
        seen_fens.add(norm)
        lo, hi = map(int, entry["band"].split("-"))
        assert lo <= entry["rating"] <= hi
        assert entry["depth"] == PV_1_PLIES[entry["set_position"] - 1]
        hist = histories[entry["id"]]
        assert len(hist["moves"]) == 8
        b = chess.Board(hist["fen"])
        for u in hist["moves"][:-1]:
            b.push_uci(u)
        assert b.fen() == chess.Board(entry["fen"]).fen()
        b.push_uci(hist["moves"][-1])
        assert b.fen() == chess.Board(entry["start_fen"]).fen()

    for set_no in range(1, len(PV_1_BANDS) * PV_1_SETS_PER_BAND + 1):
        items = [e for e in pv1 if e["set_index"] == set_no]
        assert len(items) == 9
        assert [e["depth"] for e in items] == list(PV_1_PLIES)


def test_visualize_switch(client, monkeypatch):
    monkeypatch.setenv("CTART_FEATURES", "visualize=off")
    assert client.get("/visualize").status_code == 404
    assert client.get("/visualize/0").status_code == 404
    assert client.get("/visualize/1").status_code == 404
    assert client.get("/visualize/2").status_code == 404
    assert client.get("/visualize/play?pack=pv_0").status_code == 404
    assert 'href="/visualize"' not in client.get("/").text
    monkeypatch.setenv("CTART_FEATURES", "visualize")
    home = client.get("/").text
    assert 'href="/visualize"' in home
    assert "Try visualization" in home
    hub = client.get("/visualize").text
    assert "Stage V.0" in hub and "Stage V.1" in hub and "Stage V.2" in hub
    assert 'href="/visualize/0"' in hub and 'href="/visualize/1"' in hub and 'href="/visualize/2"' in hub
    assert "1200-1300" not in hub and "2000-2100" not in hub
    assert "Prototype (dev)" in hub
    v0_page = client.get("/visualize/0").text
    assert "data-vkey=\"pv_0:mate_in_1\"" in v0_page
    assert "data-vcard=" not in v0_page
    # No per-row / per-set rating bloat in the stage HTML.
    pv0 = json.loads(PV_0_FILE.read_text(encoding="utf-8"))["puzzles"]
    sample_r = f"{min(e['rating'] for e in pv0[:5])}–{max(e['rating'] for e in pv0[:5])}"
    assert sample_r not in v0_page
    v1_page = client.get("/visualize/1").text
    assert "1200-1300" in v1_page and "2000-2100" in v1_page
    assert "data-vcard=" not in v1_page
    v2_page = client.get("/visualize/2").text
    assert "TBD" in v2_page
    assert client.get("/visualize/9").status_code == 404
    bundle = visualize_bundle()
    assert "proto" not in bundle and len(bundle["pv_0"]) == 50 and len(bundle["pv_1"]) == 324
    assert 'id="examples"' in client.get("/visualize/play?pack=proto").text
    assert 'id="examples"' in client.get("/visualize/play?pack=pv_0&track=mate_in_1").text
    assert 'id="show-tag"' in client.get("/visualize/play?pack=pv_1&set=1").text
