"""Tests for the rated Pre-alignment pack, sets, and timer metadata."""
from __future__ import annotations

import json
import re
from collections import Counter

import chess
import pytest

from app import progress
from app.content.store import store
from tactics.config import (
    PACK_FILES,
    PART1_TRACKS,
    PHASE0_LEARN_FILE,
    PHASE0_PACK_FILES,
    PREALIGNMENT_PACK_FILE,
    PREALIGNMENT_RATING_HI,
    PREALIGNMENT_RATING_LO,
    PREALIGNMENT_SET_SIZE,
    PREALIGNMENT_SETS,
    PREALIGNMENT_TIME_LIMIT,
)
from tactics.lichess import normalize_fen


@pytest.fixture(scope="module")
def client(shared_client):
    return shared_client


def _payload() -> dict:
    return json.loads(PREALIGNMENT_PACK_FILE.read_text(encoding="utf-8"))


def test_prealignment_pack_shape_and_coverage():
    payload = _payload()
    puzzles = payload["puzzles"]
    meta = payload["meta"]

    assert meta["pack"] == "pre"
    assert meta["rated"] is True
    assert meta["sets"] == PREALIGNMENT_SETS
    assert meta["set_size"] == PREALIGNMENT_SET_SIZE
    assert meta["time_limit_seconds"] == PREALIGNMENT_TIME_LIMIT
    assert len(puzzles) == PREALIGNMENT_SETS * PREALIGNMENT_SET_SIZE

    assert Counter(p["set_index"] for p in puzzles) == {
        set_index: PREALIGNMENT_SET_SIZE
        for set_index in range(1, PREALIGNMENT_SETS + 1)
    }
    assert all(1 <= p["set_position"] <= PREALIGNMENT_SET_SIZE for p in puzzles)

    ratings = [p["rating"] for p in puzzles]
    assert min(ratings) >= PREALIGNMENT_RATING_LO
    assert max(ratings) <= PREALIGNMENT_RATING_HI
    assert min(ratings) <= 1100 and max(ratings) >= 2400
    assert ratings != sorted(ratings), "sets should be shuffled, not laddered"

    assert set(p["track"] for p in puzzles) == {t.key for t in PART1_TRACKS}
    expected_subthemes = {
        sub.key for track in PART1_TRACKS for sub in track.sub_buckets
    }
    assert expected_subthemes <= {p["subtheme"] for p in puzzles}


def test_prealignment_is_unique_against_every_other_pack():
    puzzles = _payload()["puzzles"]
    ids = [p["id"] for p in puzzles]
    fens = [normalize_fen(p["start_fen"]) for p in puzzles]
    assert len(set(ids)) == len(ids)
    assert len(set(fens)) == len(fens)

    other_ids: set[str] = set()
    other_fens: set[str] = set()
    for path in (*PACK_FILES.values(), *PHASE0_PACK_FILES.values()):
        data = json.loads(path.read_text(encoding="utf-8"))
        for entry in data.get("puzzles", []):
            other_ids.add(entry["id"])
            other_fens.add(normalize_fen(entry["start_fen"]))
    learn = json.loads(PHASE0_LEARN_FILE.read_text(encoding="utf-8"))
    for chapter in learn["chapters"]:
        for example in chapter["examples"]:
            other_ids.add(example["id"])
            other_fens.add(normalize_fen(example["start_fen"]))

    assert not (set(ids) & other_ids)
    assert not (set(fens) & other_fens)


def test_prealignment_puzzles_replay_legally():
    for entry in _payload()["puzzles"]:
        board = chess.Board(entry["start_fen"])
        for uci in entry["moves"][1:]:
            move = chess.Move.from_uci(uci)
            assert move in board.legal_moves, (entry["id"], uci)
            board.push(move)
        assert 1 <= len(entry["solver_moves"]) <= 3


def test_prealignment_hub_and_set_decks(client):
    hub = client.get("/prealignment")
    assert hub.status_code == 200
    assert "Pre-alignment" in hub.text
    assert "Set 10" in hub.text

    for set_no in range(1, PREALIGNMENT_SETS + 1):
        play = client.get("/play", params={"pack": "pre", "set": set_no})
        assert play.status_code == 200
        assert f"Set {set_no}" in play.text

    default_deck = client.get("/api/deck", params={"pack": "pre"}).json()
    assert default_deck["count"] == PREALIGNMENT_SET_SIZE
    assert {item["set_index"] for item in default_deck["items"]} == {1}

    deck = client.get("/api/deck", params={"pack": "pre", "set": 4}).json()
    assert deck["count"] == PREALIGNMENT_SET_SIZE
    assert {item["set_index"] for item in deck["items"]} == {4}
    assert deck["meta"]["time_limit_seconds"] == PREALIGNMENT_TIME_LIMIT

    assert client.get("/api/deck", params={"pack": "pre", "set": 0}).status_code == 404
    assert client.get("/api/deck", params={"pack": "pre", "set": 11}).status_code == 404

    first = deck["items"][0]
    public = client.get(f"/api/puzzle/{first['id']}").json()["puzzle"]
    assert public["set_index"] == 4


def _hidden(item: dict) -> bool:
    return all(item.get(k) is None for k in ("rating", "themes", "track", "subtheme"))


def _single_move_puzzles() -> list[dict]:
    return [p for p in _payload()["puzzles"] if len(p["solver_moves"]) == 1]


def test_prealignment_hides_ratings_and_tags_until_tried(client):
    hub = client.get("/prealignment").text
    assert not re.search(r"Rated \d", hub), "the hub must not list rating ranges"

    target = _single_move_puzzles()[-1]  # the other test below uses the first one
    set_no = target["set_index"]
    deck = client.get("/api/deck", params={"pack": "pre", "set": set_no}).json()
    assert all(_hidden(item) for item in deck["items"])
    before = client.get(f"/api/puzzle/{target['id']}").json()["puzzle"]
    assert _hidden(before) and before["mate_in"] is None

    solved = client.post(
        "/api/attempt",
        json={"puzzle_id": target["id"], "uci": target["moves"][1], "ply": 0},
    ).json()
    assert solved["rating"] == target["rating"] and solved["themes"]

    after_deck = client.get("/api/deck", params={"pack": "pre", "set": set_no}).json()
    by_id = {i["id"]: i for i in after_deck["items"]}
    assert by_id[target["id"]]["rating"] == target["rating"]
    assert by_id[target["id"]]["themes"]
    assert all(_hidden(i) for pid, i in by_id.items() if pid != target["id"])
    after = client.get(f"/api/puzzle/{target['id']}").json()["puzzle"]
    assert after["rating"] == target["rating"] and after["themes"]


def test_prealignment_solves_are_rated(client):
    puzzle = _single_move_puzzles()[0]
    before = progress.user_rating()
    response = client.post(
        "/api/attempt",
        json={
            "puzzle_id": puzzle["id"],
            "uci": puzzle["moves"][1],
            "ply": 0,
            "elapsed_ms": 2500,
            "hints": 0,
            "wrong_moves": 0,
        },
    ).json()
    assert response["recorded"]["delta"] != 0
    assert progress.user_rating() != before
