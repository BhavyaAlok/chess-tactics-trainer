"""End-to-end API tests against a throwaway SQLite database."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app import db
from app.data import store
from app.main import app


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    db.DB_PATH = tmp_path_factory.mktemp("progress") / "progress.db"
    db._conn = None
    with TestClient(app) as test_client:
        yield test_client
    db.close()


@pytest.fixture(scope="module")
def p1_puzzle(client):
    deck = client.get(
        "/api/deck", params={"pack": "p1", "track": "mate_in_1"}
    ).json()
    return store.get(deck["items"][0]["id"])


def test_pages_render(client):
    for path in ("/", "/part1", "/play?pack=p2", "/play?pack=p3", "/review", "/stats", "/settings"):
        response = client.get(path)
        assert response.status_code == 200, path
        assert "Tactics" in response.text


def test_decks_hide_test_metadata(client):
    p3 = client.get("/api/deck", params={"pack": "p3"}).json()
    assert p3["count"] == 1101
    assert all(item["rating"] is None and item["themes"] is None for item in p3["items"])

    p2 = client.get("/api/deck", params={"pack": "p2"}).json()
    assert p2["items"][0]["rating"] is not None
    assert p2["items"][0]["themes"] is None

    p1 = client.get("/api/deck", params={"pack": "p1", "track": "pin_skewer_xray"}).json()
    assert p1["items"][0]["themes"]


def test_unknown_pack_and_track_are_404(client):
    assert client.get("/api/deck", params={"pack": "nope"}).status_code == 404
    assert (
        client.get("/api/deck", params={"pack": "p1", "track": "nope"}).status_code
        == 404
    )


def test_solve_records_once_and_scores_first_attempt(client):
    p2_deck = client.get("/api/deck", params={"pack": "p2"}).json()
    puzzle = next(
        store.get(item["id"])
        for item in p2_deck["items"]
        if len(store.get(item["id"])["solver_moves"]) == 1
    )
    puzzle_id = puzzle["id"]
    move = puzzle["moves"][1]
    response = client.post(
        "/api/attempt",
        json={
            "puzzle_id": puzzle_id,
            "uci": move,
            "ply": 0,
            "elapsed_ms": 2400,
            "hints": 0,
            "wrong_moves": 0,
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert body["validation"]["correct"] and body["validation"]["solved"]
    assert body["first_try"] is True
    assert body["recorded"]["delta"] != 0
    rating_after = body["recorded"]["rating_after"]

    state = client.get(f"/api/puzzle/{puzzle_id}").json()["state"]
    assert state["solved"] == 1 and state["first_solved_at"]

    replay = client.post(
        "/api/attempt",
        json={
            "puzzle_id": puzzle_id,
            "uci": move,
            "ply": 0,
            "elapsed_ms": 900,
            "hints": 0,
            "wrong_moves": 0,
        },
    ).json()
    assert replay["recorded"]["delta"] == 0
    assert replay["recorded"]["rating_after"] == rating_after
    assert client.get("/").status_code == 200


def test_wrong_move_then_hint_and_solution(client):
    deck = client.get("/api/deck", params={"pack": "p1", "track": "pin_skewer_xray"}).json()
    puzzle = store.get(deck["items"][0]["id"])

    hint = client.get(
        "/api/hint", params={"puzzle_id": puzzle["id"], "ply": 0}
    ).json()
    assert hint["from"] and hint["to"]
    assert hint["san"]

    solution = client.get(
        "/api/solution", params={"puzzle_id": puzzle["id"], "ply": 0}
    ).json()
    assert [step["uci"] for step in solution["moves"]] == list(
        puzzle["moves"][1:]
    )

    import chess

    board = chess.Board(puzzle["start_fen"])
    wrong = next(
        move.uci()
        for move in board.legal_moves
        if move.uci() != puzzle["moves"][1]
    )
    bad = client.post(
        "/api/attempt",
        json={
            "puzzle_id": puzzle["id"],
            "uci": wrong,
            "ply": 0,
            "elapsed_ms": 500,
            "hints": 0,
            "wrong_moves": 0,
        },
    ).json()
    assert bad["validation"]["correct"] is False
    assert bad["validation"]["legal"] is True

    revealed = client.post(
        "/api/finish",
        json={
            "puzzle_id": puzzle["id"],
            "result": "revealed",
            "elapsed_ms": 4000,
            "hints": 1,
            "wrong_moves": 1,
            "ply": len(puzzle["moves"]) - 1,
        },
    ).json()
    assert revealed["recorded"]["state"]["revealed"] == 1
    assert revealed["recorded"]["state"]["solved"] == 0

    mistakes = client.get("/api/deck", params={"mode": "mistakes"}).json()
    assert puzzle["id"] in {item["id"] for item in mistakes["items"]}

    wrong_deck = client.get(
        "/api/deck", params={"pack": "p1", "track": "pin_skewer_xray", "filter": "wrong"}
    ).json()
    assert puzzle["id"] in {item["id"] for item in wrong_deck["items"]}


def test_hint_or_wrong_move_marks_mistake_and_lowers_rating(client):
    # Pick an entry-level p1 puzzle (~1200) so pure Elo score=0.0 produces a negative delta even at K=2.
    deck = client.get("/api/deck", params={"pack": "p1", "track": "mate_in_1"}).json()
    puzzle = store.get(deck["items"][0]["id"])
    rating_before = db.user_rating()

    response = client.post(
        "/api/attempt",
        json={
            "puzzle_id": puzzle["id"],
            "uci": puzzle["moves"][1],
            "ply": 0,
            "elapsed_ms": 7000,
            "hints": 1,
            "wrong_moves": 0,
        },
    ).json()
    assert response["first_try"] is False
    assert response["recorded"]["delta"] < 0
    assert response["recorded"]["rating_after"] < rating_before
    state = response["recorded"]["state"]
    assert state["solved"] == 0
    assert state["wrong"] == 1
    assert state["last_result"] == "missed"
    assert state["box"] == 1
    assert state["due_at"] <= db.now_iso()

    due = client.get("/api/deck", params={"mode": "due"}).json()
    assert puzzle["id"] in {item["id"] for item in due["items"]}
    mistakes = client.get("/api/deck", params={"mode": "mistakes"}).json()
    assert puzzle["id"] in {item["id"] for item in mistakes["items"]}
    solved = client.get("/api/deck", params={"mode": "solved"}).json()
    assert puzzle["id"] not in {item["id"] for item in solved["items"]}

    # Solving it cleanly later clears it from mistakes without changing rating again.
    rating_mid = response["recorded"]["rating_after"]
    retry = client.post(
        "/api/attempt",
        json={
            "puzzle_id": puzzle["id"],
            "uci": puzzle["moves"][1],
            "ply": 0,
            "elapsed_ms": 2000,
            "hints": 0,
            "wrong_moves": 0,
        },
    ).json()
    assert retry["first_try"] is True
    assert retry["recorded"]["delta"] == 0
    assert retry["recorded"]["rating_after"] == rating_mid
    assert retry["recorded"]["state"]["solved"] == 1
    assert retry["recorded"]["state"]["box"] == 2
    mistakes_after = client.get("/api/deck", params={"mode": "mistakes"}).json()
    assert puzzle["id"] not in {item["id"] for item in mistakes_after["items"]}


def test_wrong_move_completion_lowers_rating(client):
    p2_deck = client.get("/api/deck", params={"pack": "p2"}).json()
    puzzle = next(
        store.get(item["id"])
        for item in p2_deck["items"]
        if len(store.get(item["id"])["solver_moves"]) == 1
        and db.get_state(item["id"]) is None
    )
    rating_before = db.user_rating()
    response = client.post(
        "/api/attempt",
        json={
            "puzzle_id": puzzle["id"],
            "uci": puzzle["moves"][1],
            "ply": 0,
            "elapsed_ms": 3000,
            "hints": 0,
            "wrong_moves": 1,
        },
    ).json()
    assert response["first_try"] is False
    assert response["recorded"]["delta"] < 0
    assert response["recorded"]["rating_after"] < rating_before
    assert response["recorded"]["state"]["solved"] == 0
    assert response["recorded"]["state"]["wrong"] == 1


def test_skip_after_wrong_move_records_mistake_and_lowers_rating(client):
    p2_deck = client.get("/api/deck", params={"pack": "p2"}).json()
    puzzles = [
        store.get(item["id"])
        for item in p2_deck["items"]
        if db.get_state(item["id"]) is None
    ]
    clean_skip = puzzles[0]
    rating_before = db.user_rating()
    res_clean = client.post(
        "/api/finish",
        json={
            "puzzle_id": clean_skip["id"],
            "result": "skipped",
            "elapsed_ms": 1000,
            "hints": 0,
            "wrong_moves": 0,
            "ply": 0,
        },
    ).json()
    assert res_clean["recorded"] is None
    assert db.user_rating() == rating_before
    assert db.get_state(clean_skip["id"]) is None

    failed_skip = puzzles[1]
    res_failed = client.post(
        "/api/finish",
        json={
            "puzzle_id": failed_skip["id"],
            "result": "skipped",
            "elapsed_ms": 2000,
            "hints": 0,
            "wrong_moves": 1,
            "ply": 0,
        },
    ).json()
    assert res_failed["recorded"]["delta"] < 0
    assert res_failed["recorded"]["rating_after"] < rating_before
    assert res_failed["recorded"]["state"]["solved"] == 0
    assert res_failed["recorded"]["state"]["wrong"] == 1
    assert res_failed["recorded"]["state"]["last_result"] == "missed"
    mistakes = client.get("/api/deck", params={"mode": "mistakes"}).json()
    assert failed_skip["id"] in {item["id"] for item in mistakes["items"]}


def test_finish_rejects_unknown_results(client, p1_puzzle):
    response = client.post(
        "/api/finish", json={"puzzle_id": p1_puzzle["id"], "result": "hacked"}
    )
    assert response.status_code == 400


def test_export_reset_and_import(client):
    exported = client.get("/api/export").json()
    assert exported["tables"]["puzzle_state"]
    rating = exported["tables"]["meta"]

    assert client.post("/api/reset", json={"confirm": "nope"}).status_code == 400
    assert client.post("/api/reset", json={"confirm": "RESET"}).status_code == 200
    assert client.get("/api/deck", params={"mode": "mistakes"}).json()["count"] == 0

    imported = client.post("/api/import", json=exported).json()
    assert imported["imported"]["puzzle_state"] == len(exported["tables"]["puzzle_state"])
    assert imported["rating"] == db.user_rating()
    states = db.all_states()
    assert len(states) == len(exported["tables"]["puzzle_state"])
    assert exported["tables"]["meta"] == rating
