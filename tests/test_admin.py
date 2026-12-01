"""Admin Mode: viewer, swaps, pending flags and analysis links.

The candidate pool is huge (an optional 400k-row build artifact), so these tests
use an in-memory fake with the same interface instead of depending on it.
"""
from __future__ import annotations

import copy

import pytest
from fastapi.testclient import TestClient

from app import admin_state, candidates, db
from app.data import store
from app.main import app

CANDIDATE_ID = "candTEST01"


def _candidate() -> dict:
    base = copy.deepcopy(store.originals["p2"][0])
    base["id"] = CANDIDATE_ID
    base["pack"] = None
    return {
        "id": CANDIDATE_ID,
        "fen": base["fen"],
        "start_fen": base["start_fen"],
        "moves": list(base["moves"]),
        "solver_moves": list(base["solver_moves"]),
        "rating": base["rating"],
        "rd": base["rd"],
        "popularity": base["popularity"],
        "plays": base["plays"],
        "themes": ["fork", "middlegame"],
        "game_url": base.get("game_url", ""),
        "opening_tags": list(base.get("opening_tags") or []),
    }


@pytest.fixture()
def admin_client(tmp_path, monkeypatch):
    db.close()
    monkeypatch.setattr(admin_state, "PATH", tmp_path / "admin.json")
    admin_state._state = None
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "progress.db")
    db._conn = None

    store.load()
    candidate = _candidate()
    monkeypatch.setattr(candidates, "available", lambda: True)
    monkeypatch.setattr(
        candidates,
        "meta",
        lambda: {
            "count": 1,
            "min_rating": candidate["rating"],
            "max_rating": candidate["rating"],
            "themes": len(candidate["themes"]),
            "seed": 1,
        },
    )
    monkeypatch.setattr(
        candidates,
        "get",
        lambda cid: {**candidate, "id": cid},
    )
    monkeypatch.setattr(candidates, "search", lambda **kwargs: [candidate])
    store.load()

    with TestClient(app) as client:
        yield client, candidate

    admin_state.reset()
    store.load()
    db.close()


def test_admin_pages_render(admin_client):
    client, _ = admin_client
    for path in (
        "/admin",
        "/admin/puzzles",
        "/admin/puzzles?pack=p1&track=pin_skewer_xray",
        "/admin/puzzles?status=pending",
    ):
        response = client.get(path)
        assert response.status_code == 200, path
        assert "Admin" in response.text

    puzzle_id = store.entries("p1")[0]["id"]
    detail = client.get(f"/admin/puzzle/{puzzle_id}")
    assert detail.status_code == 200
    assert puzzle_id in detail.text
    assert "Analyze on Lichess" in detail.text


def test_swap_keeps_slot_and_can_be_restored(admin_client):
    client, candidate = admin_client
    slot = store.entries("p1")[5]
    slot_id = slot["id"]
    slot_pos = [e["id"] for e in store.ordered("p1")].index(slot_id)

    response = client.post(
        "/api/admin/swap", json={"puzzle_id": slot_id, "new_id": CANDIDATE_ID}
    )
    assert response.status_code == 200, response.text
    assert response.json()["redirect"] == f"/admin/puzzle/{CANDIDATE_ID}"

    deck = client.get("/api/deck", params={"pack": "p1"}).json()
    ids = [item["id"] for item in deck["items"]]
    assert CANDIDATE_ID in ids
    assert slot_id not in ids
    assert store.ordered("p1")[slot_pos]["id"] == CANDIDATE_ID

    swapped = store.get(CANDIDATE_ID)
    assert swapped["slot_id"] == slot_id
    assert swapped["track"] == slot["track"]
    assert swapped["track_index"] == slot["track_index"]
    assert swapped["rating"] == candidate["rating"]

    assert client.get(f"/admin/puzzle/{CANDIDATE_ID}").status_code == 200
    assert f"start={CANDIDATE_ID}" in client.get(
        f"/admin/puzzle/{CANDIDATE_ID}"
    ).text
    assert client.get(f"/admin/puzzle/{slot_id}").status_code == 200

    restored = client.post("/api/admin/restore", json={"puzzle_id": slot_id})
    assert restored.status_code == 200
    ids = [
        item["id"]
        for item in client.get("/api/deck", params={"pack": "p1"}).json()["items"]
    ]
    assert slot_id in ids and CANDIDATE_ID not in ids


def test_swap_rejects_puzzles_already_in_the_packs(admin_client):
    client, _ = admin_client
    slot = store.entries("p1")[0]["id"]
    other = store.entries("p2")[0]["id"]
    response = client.post(
        "/api/admin/swap", json={"puzzle_id": slot, "new_id": other}
    )
    assert response.status_code == 409


def test_pending_flag_filters_and_survives_reload(admin_client):
    client, _ = admin_client
    puzzle_id = store.entries("p2")[0]["id"]

    response = client.post(
        "/api/admin/pending", json={"puzzle_id": puzzle_id, "pending": True}
    )
    assert response.status_code == 200
    assert client.get("/api/admin/state").json()["pending"] == [puzzle_id]

    listing = client.get("/admin/puzzles", params={"status": "pending"}).text
    assert puzzle_id in listing
    assert "1 matching puzzles" in listing or "matching puzzles" in listing

    client.post("/api/admin/pending", json={"puzzle_id": puzzle_id, "pending": False})
    assert client.get("/api/admin/state").json()["pending"] == []


def test_candidate_api_returns_rated_replacements(admin_client):
    client, candidate = admin_client
    puzzle_id = store.entries("p1")[0]["id"]
    response = client.get(
        "/api/admin/candidates", params={"puzzle_id": puzzle_id, "window": 200}
    )
    assert response.status_code == 200
    body = response.json()
    assert body["count"] == 1
    assert body["items"][0]["id"] == CANDIDATE_ID
    assert body["items"][0]["solver_count"] == len(candidate["solver_moves"])


def test_analysis_links_include_only_played_moves(admin_client):
    client, _ = admin_client
    puzzle = next(p for p in store.entries("p1") if len(p["moves"]) >= 3)
    start = client.get(
        "/api/analysis", params={"puzzle_id": puzzle["id"], "ply": 0}
    ).json()
    assert start["ply"] == 0
    assert start["fen"] == puzzle["start_fen"]
    assert start["lichess_position"] == (
        "https://lichess.org/analysis/" + puzzle["start_fen"].replace(" ", "_")
    )
    assert "chess.com/analysis?fen=" in start["chesscom"]

    later = client.get(
        "/api/analysis", params={"puzzle_id": puzzle["id"], "ply": 2}
    ).json()
    assert later["ply"] == 2
    assert later["fen"] != start["fen"]
    # Two plies means one solver move plus the opponent reply.
    assert "SetUp" in later["pgn"] or "FEN" in later["pgn"]


def test_custom_fen_can_replace_a_slot(admin_client):
    client, _ = admin_client
    slot = store.entries("p1")[8]
    slot_id = slot["id"]
    fen = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"

    response = client.post(
        "/api/admin/custom",
        json={
            "puzzle_id": slot_id,
            "fen": fen,
            "moves": "e4",
            "rating": 1500,
            "themes": "custom",
        },
    )
    assert response.status_code == 200, response.text
    redirect = response.json()["redirect"]
    assert redirect.startswith("/admin/puzzle/custom_")
    custom_id = redirect.rsplit("/", 1)[-1]

    puzzle = store.get(custom_id)
    assert puzzle["start_fen"] == fen
    assert puzzle["solver_moves"] == ["e2e4"]
    assert puzzle["slot_id"] == slot_id
    assert puzzle["rating"] == 1500

    deck_ids = [
        item["id"]
        for item in client.get("/api/deck", params={"pack": "p1"}).json()["items"]
    ]
    assert custom_id in deck_ids and slot_id not in deck_ids

    played = client.post(
        "/api/attempt",
        json={
            "puzzle_id": custom_id,
            "uci": "e2e4",
            "ply": 0,
            "elapsed_ms": 1200,
            "hints": 0,
            "wrong_moves": 0,
        },
    ).json()
    assert played["validation"]["correct"] and played["validation"]["solved"]
    assert played["first_try"] is True

    assert client.get(f"/admin/puzzle/{custom_id}").status_code == 200
    assert client.get("/admin").status_code == 200
    restored = client.post("/api/admin/restore", json={"puzzle_id": slot_id})
    assert restored.status_code == 200
    assert store.get(slot_id)["id"] == slot_id


def test_custom_fen_supports_multi_move_lines(admin_client):
    client, _ = admin_client
    slot_id = store.entries("p1")[9]["id"]
    fen = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"
    created = client.post(
        "/api/admin/custom",
        json={
            "puzzle_id": slot_id,
            "fen": fen,
            "moves": "e4 e5 Nf3",
            "rating": 1500,
        },
    )
    assert created.status_code == 200, created.text
    custom_id = created.json()["redirect"].rsplit("/", 1)[-1]
    assert store.get(custom_id)["solver_moves"] == ["e2e4", "g1f3"]

    first = client.post(
        "/api/attempt",
        json={
            "puzzle_id": custom_id,
            "uci": "e2e4",
            "ply": 0,
            "elapsed_ms": 1200,
            "hints": 0,
            "wrong_moves": 0,
        },
    ).json()
    assert first["validation"]["correct"] and not first["validation"]["solved"]
    assert first["validation"]["reply"]["uci"] == "e7e5"
    assert first["validation"]["next_ply"] == 2

    second = client.post(
        "/api/attempt",
        json={
            "puzzle_id": custom_id,
            "uci": "g1f3",
            "ply": 2,
            "elapsed_ms": 1800,
            "hints": 0,
            "wrong_moves": 0,
        },
    ).json()
    assert second["validation"]["correct"] and second["validation"]["solved"]


def test_custom_fen_rejects_bad_input(admin_client):
    client, _ = admin_client
    slot_id = store.entries("p1")[0]["id"]
    bad_fen = client.post(
        "/api/admin/custom",
        json={
            "puzzle_id": slot_id,
            "fen": "not a fen",
            "moves": "e4",
            "rating": 1500,
        },
    )
    assert bad_fen.status_code == 400

    even_line = client.post(
        "/api/admin/custom",
        json={
            "puzzle_id": slot_id,
            "fen": "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
            "moves": "e4 e5",
            "rating": 1500,
        },
    )
    assert even_line.status_code == 400
    assert "solver" in even_line.json()["detail"].lower()


def test_custom_fen_rejects_positions_already_in_the_packs(admin_client):
    client, _ = admin_client
    other = next(
        p for p in store.entries("p1") if len(p["solver_moves"]) == 1
    )
    slot_id = store.entries("p1")[1]["id"]
    response = client.post(
        "/api/admin/custom",
        json={
            "puzzle_id": slot_id,
            "fen": other["start_fen"],
            "moves": other["solver_moves"][0],
            "rating": 1500,
        },
    )
    assert response.status_code == 409
    assert "already" in response.json()["detail"]


def test_analysis_rejects_past_end_and_unknown_puzzles(admin_client):
    client, _ = admin_client
    puzzle = store.entries("p1")[0]
    assert (
        client.get(
            "/api/analysis",
            params={"puzzle_id": puzzle["id"], "ply": len(puzzle["moves"])},
        ).status_code
        == 400
    )
    assert (
        client.get("/api/analysis", params={"puzzle_id": "nope", "ply": 0}).status_code
        == 404
    )
