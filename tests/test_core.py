"""Minimal core functional tests: chess rules, progress math, live API, static build."""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone

import chess
import pytest
from fastapi.testclient import TestClient

from app import features
from app.content.store import store
from app.domain import packs
from app.domain.game import validate_move
from app.main import app
from app.progress import rating, srs
from scripts.build_static import build_static

CORE_PAGES = (
    "/",
    "/phase1",
    "/phase1/chapters",
    "/phase1/mate_in_1",
    "/phase2",
    "/phase3",
    "/phase3/1",
    "/phase3/2",
    "/phase3/3",
    "/prealignment",
    "/play?pack=p2_1&track=mate_in_1",
    "/play?pack=p3_1&set=1",
    "/play?pack=p3_2&set=1",
    "/play?pack=p3_3&set=1",
    "/review",
    "/stats",
    "/settings",
    "/admin",
    "/admin/phase1",
)

CORE_PACKS = ("p1_tagged", "p1_mixed", "p2_1", "p3_1", "p3_2", "p3_3", "pre")


def _single_move_p3_2_id(http, *, skip: int = 0) -> str:
    for set_no in range(1, 52):
        for item in http.get("/api/deck", params={"pack": "p3_2", "set": set_no}).json()["items"]:
            moves = http.get(
                "/api/solution", params={"puzzle_id": item["id"], "ply": 0}
            ).json()["moves"]
            if len(moves) == 1:
                if skip == 0:
                    return item["id"]
                skip -= 1
    raise AssertionError("no one-move puzzle in p3_2")


def _wrong_legal_move(http, puzzle_id: str) -> str:
    puzzle = http.get(f"/api/puzzle/{puzzle_id}").json()["puzzle"]
    expected = http.get(
        "/api/solution", params={"puzzle_id": puzzle_id, "ply": 0}
    ).json()["moves"][0]["uci"]
    board = chess.Board(puzzle["start_fen"])
    for move in board.legal_moves:
        if move.uci() == expected:
            continue
        board.push(move)
        mates = board.is_checkmate()
        board.pop()
        if not mates:
            return move.uci()
    raise AssertionError("no wrong legal move available")


def _play_solution(http, puzzle_id: str, **stats) -> dict:
    moves = http.get(
        "/api/solution", params={"puzzle_id": puzzle_id, "ply": 0}
    ).json()["moves"]
    final: dict = {}
    for ply in range(0, len(moves), 2):
        resp = http.post(
            "/api/attempt",
            json={"puzzle_id": puzzle_id, "uci": moves[ply]["uci"], "ply": ply, **stats},
        )
        assert resp.status_code == 200, resp.text
        final = resp.json()
        assert final["validation"]["correct"], final
    assert final["validation"]["solved"]
    return final


# ------------------------------------------------------------------ pages & packs


def test_core_pages_render_inside_app_shell(http):
    for path in CORE_PAGES:
        resp = http.get(path)
        assert resp.status_code == 200, path
        assert 'class="sidebar"' in resp.text and "Traceback" not in resp.text


def test_play_page_has_board_mount(http):
    html = http.get("/play?pack=p2_1&track=mate_in_1").text
    assert '<div id="board"></div>' in html
    assert "/static/js/play.js" in html


def test_every_core_pack_loads_valid_puzzles(http):
    for pack in CORE_PACKS:
        params = {"pack": pack, "set": 1} if pack in packs.SET_PACKS else {"pack": pack}
        deck = http.get("/api/deck", params=params).json()
        assert deck["count"] == deck["total"] > 0, pack
        puzzle = http.get(f"/api/puzzle/{deck['items'][0]['id']}").json()["puzzle"]
        board = chess.Board(puzzle["start_fen"])
        assert board.is_valid()
        assert puzzle["solver_moves"] >= 1


def test_phase3_sets_ascend_within_each_set(http):
    for pack, sets in (("p3_1", 180), ("p3_2", 51)):
        deck = http.get("/api/deck", params={"pack": pack, "set": 1}).json()
        ratings = [i["rating"] for i in deck["items"]]
        assert ratings == sorted(ratings) and ratings[0] < ratings[-1]
        assert http.get(f"/api/deck?pack={pack}&set={sets}").status_code == 200


def test_disabled_feature_returns_404_everywhere(state_dir, monkeypatch):
    monkeypatch.setenv(features.ENV_VAR, "prealignment=off")
    try:
        with TestClient(app) as client:
            assert "pre" not in store.packs
            assert client.get("/prealignment").status_code == 404
            assert client.get("/play?pack=pre").status_code == 404
            assert client.get("/api/deck?pack=pre").status_code == 404
            assert "Pre-alignment" not in client.get("/").text
            assert client.get("/play?pack=p3_2&set=1").status_code == 200
    finally:
        monkeypatch.undo()
        store.load()


# ------------------------------------------------------------------ core chess & SRS


def test_move_validation_handles_special_and_multi_move_lines(loaded_store):
    castle = store.get("8cHLj")
    assert castle is not None
    res = validate_move(castle, "e1c1", 0)
    assert res["correct"] and not res["solved"] and res["san"] == "O-O-O"

    promo = store.get("1U4ev")
    assert promo is not None
    res = validate_move(promo, "e2e1n", 0)
    assert res["correct"] and res["san"] == "e1=N+"


def test_rating_and_leitner_srs_basics():
    now = datetime(2026, 1, 10, 12, 0, tzinfo=timezone.utc)
    solved = srs.next_state(
        None,
        puzzle_id="p1",
        pack=packs.P3_2,
        track=None,
        clean_solve=True,
        stored_result="solved",
        elapsed_ms=2000,
        hints=0,
        wrong_moves=0,
        now=now,
    )
    assert solved["box"] == 1 and solved["solved"] == 1

    later = srs.next_state(
        solved,
        puzzle_id="p1",
        pack=packs.P3_2,
        track=None,
        clean_solve=True,
        stored_result="solved",
        elapsed_ms=1500,
        hints=0,
        wrong_moves=0,
        now=now,
    )
    assert later["box"] == 2 and later["best_time_ms"] == 1500

    missed = srs.next_state(
        later,
        puzzle_id="p1",
        pack=packs.P3_2,
        track=None,
        clean_solve=False,
        stored_result="missed",
        elapsed_ms=1000,
        hints=0,
        wrong_moves=1,
        now=now,
    )
    assert missed["box"] == 1 and missed["wrong"] == 1

    gain, new_r = rating.rating_change(rating=1500, puzzle_rating=1500, pack=packs.P3_2, score=1.0)
    loss, low_r = rating.rating_change(rating=1500, puzzle_rating=1500, pack=packs.P3_2, score=0.0)
    assert gain > 0 and new_r > 1500 and loss < 0 and low_r < 1500


# ------------------------------------------------------------------ live gameplay & progress


def test_wrong_move_hint_and_solve_flow(http):
    puzzle_id = _single_move_p3_2_id(http)
    wrong = _wrong_legal_move(http, puzzle_id)

    bad = http.post("/api/attempt", json={"puzzle_id": puzzle_id, "uci": wrong, "ply": 0}).json()
    assert bad["validation"]["correct"] is False

    hint = http.get("/api/hint", params={"puzzle_id": puzzle_id, "ply": 0}).json()
    expected = http.get("/api/solution", params={"puzzle_id": puzzle_id, "ply": 0}).json()["moves"][0]["uci"]
    assert hint["from"] + hint["to"] == expected[:4]

    good = _play_solution(http, puzzle_id, wrong_moves=1)
    assert good["recorded"]["state"]["solved"] == 0
    assert puzzle_id in {i["id"] for i in http.get("/api/deck", params={"mode": "mistakes"}).json()["items"]}


def test_clean_solve_multi_move_and_reveal(http):
    for item in http.get("/api/deck", params={"pack": "p2_1", "track": "all"}).json()["items"]:
        moves = http.get("/api/solution", params={"puzzle_id": item["id"], "ply": 0}).json()["moves"]
        if len(moves) >= 3:
            first = http.post(
                "/api/attempt", json={"puzzle_id": item["id"], "uci": moves[0]["uci"], "ply": 0}
            ).json()
            assert first["validation"]["correct"] and not first["validation"]["solved"]
            assert first["validation"]["reply"]["uci"] == moves[1]["uci"]
            break
    else:
        pytest.fail("no multi-move puzzle found")

    clean_id = _single_move_p3_2_id(http, skip=1)
    res = _play_solution(http, clean_id, elapsed_ms=1800)
    assert res["first_try"] is True and res["recorded"]["state"]["solved"] == 1
    assert clean_id in {i["id"] for i in http.get("/api/deck", params={"mode": "solved"}).json()["items"]}
    assert http.get("/stats").status_code == 200

    rev_id = http.get("/api/deck", params={"pack": "p3_2", "set": 1}).json()["items"][-1]["id"]
    rev = http.post("/api/finish", json={"puzzle_id": rev_id, "result": "revealed"}).json()
    assert rev["recorded"]["state"]["revealed"] == 1 and rev["recorded"]["state"]["solved"] == 0


def test_phase1_example_completion(http):
    html = http.get("/phase1/mate_in_1").text
    payload = re.search(
        r'<script id="phase1-chapter-data" type="application/json">(.*?)</script>',
        html,
        re.DOTALL,
    )
    assert payload
    example = json.loads(payload.group(1))["examples"][0]
    moves = http.get("/api/phase1/solution", params={"example_id": example["id"], "ply": 0}).json()["moves"]
    done = False
    for ply in range(0, len(moves), 2):
        body = http.post(
            "/api/phase1/attempt",
            json={"example_id": example["id"], "uci": moves[ply]["uci"], "ply": ply},
        ).json()
        assert body["validation"]["correct"]
        done = body["completed"]
    assert done


def test_export_reset_import_round_trip(http):
    snapshot = http.get("/api/export").json()
    assert snapshot["tables"]["puzzle_state"]

    assert http.post("/api/reset", json={"confirm": "nope"}).status_code == 400
    assert http.post("/api/reset", json={"confirm": "RESET"}).json()["ok"]
    assert http.get("/api/export").json()["tables"]["puzzle_state"] == []

    restored = http.post("/api/import", json=snapshot)
    assert restored.status_code == 200
    assert http.get("/api/export").json()["tables"]["puzzle_state"] == snapshot["tables"]["puzzle_state"]


# ------------------------------------------------------------------ static build


def test_static_build_excludes_admin_and_respects_disabled_feature(tmp_path, monkeypatch):
    out_on = tmp_path / "dist_on"
    summary = build_static(out_on, base_path="/chess-tactics-player")
    assert summary["pages"] >= 14
    assert not (out_on / "admin").exists()
    assert (out_on / "data/packs/p2_1.json").exists()
    assert (out_on / "data/packs/p3_1.json").exists()
    assert (out_on / "phase3/1/index.html").exists()

    monkeypatch.setenv(features.ENV_VAR, "prealignment=off")
    out_off = tmp_path / "dist_off"
    try:
        build_static(out_off)
    finally:
        monkeypatch.undo()
        store.load()
    assert not (out_off / "prealignment").exists()
    assert not (out_off / "data/packs/pre.json").exists()
