"""Core functional tests covering real user-facing systems and invariants."""
from __future__ import annotations

import json
import re
import sqlite3
from datetime import datetime, timedelta, timezone

import chess
import pytest
from fastapi.testclient import TestClient

from app import features, progress
from app.content.store import store
from app.domain import packs
from app.domain.game import analysis_links, validate_move
from app.main import app
from app.progress import connection, rating
from scripts.build_static import build_static
from tactics.bake_admin import bake_admin_to_packs
from tactics.config import PACK_FILES, PART1_TRACKS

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
    "/play?pack=p2_1&track=mate_in_1",
    "/play?pack=p3_1&set=1",
    "/play?pack=p3_2&set=1",
    "/play?pack=p3_3&set=1",
    "/review",
    "/stats",
    "/analysis",
    "/settings",
    "/admin",
    "/admin/phase1",
)

CORE_PACKS = ("p1_tagged", "p1_mixed", "p2_1", "p3_1", "p3_2", "p3_3")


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


# ------------------------------------------------------------------ pages & navigation


def test_core_pages_render_inside_app_shell(http):
    for path in CORE_PAGES:
        resp = http.get(path)
        assert resp.status_code == 200, path
        assert 'class="sidebar"' in resp.text and "Traceback" not in resp.text


def test_legacy_urls_redirect_and_legacy_packs_resolve(http):
    for old, target in (
        ("/phase0", "/phase1"),
        ("/phase0/chapters", "/phase1/chapters"),
        ("/phase0/mate_in_1", "/phase1/mate_in_1"),
        ("/part1", "/phase2"),
        ("/admin/phase0", "/admin/phase1"),
    ):
        resp = http.get(old, follow_redirects=False)
        assert resp.status_code in (302, 307)
        assert resp.headers["location"].endswith(target)
    assert http.get("/play?pack=p1&track=mate_in_1").status_code == 200
    assert http.get("/api/deck", params={"pack": "p2", "set": 1}).json()["pack"] == "p3_2"


def test_play_page_mounts_board_and_controls(http):
    html = http.get("/play?pack=p2_1&track=mate_in_1").text
    for marker in ('id="board"', 'id="turn-bar"', 'id="turn-next-btn"', 'id="hint-btn"', 'id="solution-btn"'):
        assert marker in html
    assert "/static/js/play.js" in html


# ------------------------------------------------------------------ packs & phase rules


def test_every_core_pack_loads_valid_puzzles(http):
    for pack in CORE_PACKS:
        params = {"pack": pack, "set": 1} if pack in packs.SET_PACKS else {"pack": pack}
        deck = http.get("/api/deck", params=params).json()
        assert deck["count"] == deck["total"] > 0, pack
        puzzle = http.get(f"/api/puzzle/{deck['items'][0]['id']}").json()["puzzle"]
        assert chess.Board(puzzle["start_fen"]).is_valid()
        assert puzzle["solver_moves"] >= 1


def test_every_phase2_track_has_playable_deck(http):
    for track in PART1_TRACKS:
        deck = http.get("/api/deck", params={"pack": "p2_1", "track": track.key}).json()
        assert deck["count"] == track.count, track.key
        assert deck["items"][0]["themes"] is not None


def test_phase3_1_has_180_ascending_daily_sets_with_hidden_themes(http):
    for set_no in (1, 90, 180):
        deck = http.get("/api/deck", params={"pack": "p3_1", "set": set_no}).json()
        assert 5 <= deck["count"] <= 7
        ratings = [i["rating"] for i in deck["items"]]
        assert all(r is not None and 1200 <= r <= 2500 for r in ratings)
        assert ratings == sorted(ratings)
        assert all(i["themes"] is None for i in deck["items"])
    assert http.get("/api/deck", params={"pack": "p3_1", "set": 181}).status_code == 404


def test_phase3_2_and_3_3_have_starter_then_nine_puzzle_sets(http):
    expected_counts = [3] + [9] * 122
    for section, show_rating in ((2, True), (3, False)):
        pack = f"p3_{section}"
        page = http.get(f"/phase3/{section}")
        assert page.status_code == 200
        assert ">Starter Set</span>" in page.text
        assert 'data-p3-set="123" data-count="9"' in page.text

        ids = []
        for set_no, count in enumerate(expected_counts, start=1):
            response = http.get("/api/deck", params={"pack": pack, "set": set_no})
            assert response.status_code == 200
            deck = response.json()
            assert deck["count"] == count
            if set_no == 1:
                assert deck["title"].endswith("Starter Set")
            for position, item in enumerate(deck["items"], start=1):
                assert (item["set_index"], item["set_position"]) == (set_no, position)
                assert item["themes"] is None
                assert (item["rating"] is not None) == show_rating
                ids.append(item["id"])
        assert len(ids) == len(set(ids)) == 1101
        assert http.get("/api/deck", params={"pack": pack, "set": 124}).status_code == 404


# ------------------------------------------------------------------ chess rules & analysis


def test_move_validation_handles_special_and_multi_move_lines(loaded_store):
    castle = store.get("8cHLj")
    assert castle is not None
    res = validate_move(castle, "e1c1", 0)
    assert res["correct"] and not res["solved"] and res["san"] == "O-O-O"

    en_passant = store.get("DS34B")
    assert en_passant is not None
    assert validate_move(en_passant, "g4h3", 0)["san"] == "gxh3"

    promo = store.get("1U4ev")
    assert promo is not None
    promo_res = validate_move(promo, "e2e1n", 0)
    assert promo_res["correct"] and promo_res["san"] == "e1=N+"


def test_alternative_checkmate_is_accepted_as_solve():
    board = chess.Board("6k1/5ppp/8/8/Q7/8/8/4R1K1 b - - 0 1")
    board.push_uci("g8h8")
    synthetic = {
        "id": "altmate",
        "start_fen": board.fen(),
        "moves": ["g8h8", "e1e8"],
        "solver_moves": ["e1e8"],
    }
    res = validate_move(synthetic, "a4e8", 0)
    assert res["correct"] and res["solved"] and res["mate"]


def test_analysis_links_include_only_played_moves(loaded_store):
    puzzle = store.get("HEfrI")
    assert puzzle is not None
    at_start = analysis_links(puzzle, 0)
    assert "Rxf2" not in at_start["pgn"] and "Rxh2" not in at_start["pgn"]
    assert "lichess.org/analysis/" in at_start["lichess_position"]
    after_two = analysis_links(puzzle, 2)
    assert "Rfxf2+" in after_two["pgn"]
    assert "Rxh2" not in after_two["pgn"]


# ------------------------------------------------------------------ Elo, SRS & migration


def test_rating_and_recovery(client):
    pid = client.get("/api/deck?pack=p2_1&track=mate_in_1").json()["items"][0]["id"]
    fail = {"puzzle_id":pid,"result":"revealed","elapsed_ms":4200}
    client.post("/api/finish", json=fail)
    before = progress.user_rating()
    for recovery in (1,2):
        state = _play_solution(client, pid)["recorded"]["state"]
        assert state["recovery_count"] == recovery
        assert state["first_time_ms"] == 4200 and state["first_result"] == "failed"
        assert bool(progress.mistakes()) == (recovery == 1)
    client.post("/api/finish",json=fail)
    assert progress.get_state(pid)["times_failed"] == 2
    assert progress.get_state(pid)["recovery_count"] == 0
    assert progress.user_rating() == before

    assert rating.k_factor(packs.P2_1) == 2
    assert rating.k_factor(packs.P3_1) == rating.k_factor(packs.P3_2) == rating.k_factor(packs.P3_3) == 24
    assert packs.is_rated(packs.P1_TAGGED) is False
    assert packs.is_rated(packs.P3_1) is True


def test_legacy_pack_migration_is_idempotent(state_dir):
    db_path = state_dir / "progress.db"
    progress.close()
    con = sqlite3.connect(db_path)
    con.executescript("""
        CREATE TABLE puzzle_state(puzzle_id TEXT PRIMARY KEY, pack TEXT, last_seen_at TEXT, attempts INTEGER DEFAULT 1);
        CREATE TABLE attempts(id INTEGER PRIMARY KEY, puzzle_id TEXT);
        CREATE TABLE sessions(id INTEGER PRIMARY KEY);
        CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT);
    """)
    con.execute(
        "INSERT INTO puzzle_state(puzzle_id, pack, last_seen_at) VALUES ('a', 'p0_tagged', '2026-01-01'), ('b', 'p1', '2026-01-01'), ('c', 'p2', '2026-01-01'), ('d', 'p3', '2026-01-01')"
    )
    con.commit()
    con.close()

    states = progress.all_states()
    assert {k: v["pack"] for k, v in states.items()} == {
        "a": "p1_tagged", "b": "p2_1", "c": "p3_2", "d": "p3_3",
    }
    assert progress.all_states()["b"]["pack"] == "p2_1"
    copies = list(state_dir.glob("progress.db-v1-*.bak"))
    assert len(copies) == 1
    backup = sqlite3.connect(copies[0])
    assert backup.execute("SELECT pack FROM puzzle_state WHERE puzzle_id='b'").fetchone()[0] == "p1"
    backup.close()
    assert not connection.fetch_all("SELECT name FROM sqlite_master WHERE name IN ('attempts','sessions')")
    progress.close()
    progress.init()
    assert list(state_dir.glob("progress.db-v1-*.bak")) == copies


# ------------------------------------------------------------------ live gameplay, review & stats


def test_wrong_move_hint_solve_and_review_rendering(http):
    puzzle_id = _single_move_p3_2_id(http)
    wrong = _wrong_legal_move(http, puzzle_id)

    bad = http.post("/api/attempt", json={"puzzle_id": puzzle_id, "uci": wrong, "ply": 0}).json()
    assert bad["validation"]["correct"] is False

    hint = http.get("/api/hint", params={"puzzle_id": puzzle_id, "ply": 0}).json()
    expected = http.get("/api/solution", params={"puzzle_id": puzzle_id, "ply": 0}).json()["moves"][0]["uci"]
    assert hint["from"] + hint["to"] == expected[:4]

    good = _play_solution(http, puzzle_id, wrong_moves=1)
    assert good["recorded"]["state"]["status"] == "failed"
    assert puzzle_id in {i["id"] for i in http.get("/api/deck", params={"mode": "mistakes"}).json()["items"]}
    rev_page = http.get("/review")
    assert rev_page.status_code == 200 and "Mistake Notebook" in rev_page.text


def test_clean_solve_multi_move_reveal_and_deck_filters(http):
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
    assert res["first_try"] is True and res["recorded"]["state"]["status"] == "solved"
    set_no = http.get(f"/api/puzzle/{clean_id}").json()["puzzle"]["set_index"]
    solved = http.get("/api/deck", params={"pack":"p3_2", "set":set_no, "filter":"solved"}).json()
    assert clean_id in {i["id"] for i in solved["items"]}
    assert clean_id not in {i["id"] for i in http.get("/api/deck?mode=mistakes").json()["items"]}
    assert http.get("/stats").status_code == 200

    rev_id = http.get("/api/deck", params={"pack": "p3_2", "set": 1}).json()["items"][-1]["id"]
    rev = http.post("/api/finish", json={"puzzle_id": rev_id, "result": "revealed"}).json()
    assert rev["recorded"]["state"]["status"] == "failed"
    revealed_deck = http.get("/api/deck", params={"pack": "p3_2", "set": 1, "filter": "failed"}).json()
    assert rev_id in {i["id"] for i in revealed_deck["items"]}


def test_notebook_queue_includes_revealed_and_excludes_future_solve(http):
    set2 = http.get("/api/deck", params={"pack": "p3_2", "set": 2}).json()["items"]
    due_id = set2[0]["id"]
    future_id = set2[1]["id"]
    http.post("/api/finish", json={"puzzle_id": due_id, "result": "revealed"})
    _play_solution(http, future_id)
    due_ids = {i["id"] for i in http.get("/api/deck", params={"mode": "mistakes"}).json()["items"]}
    assert due_id in due_ids and future_id not in due_ids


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


def test_export_reset_import_round_trip_and_invalid_import(http):
    snapshot = http.get("/api/export").json()
    assert snapshot["tables"]["puzzle_state"]

    assert http.post("/api/reset", json={"confirm": "nope"}).status_code == 400
    assert http.post("/api/reset", json={"confirm": "RESET"}).json()["ok"]
    assert http.get("/api/export").json()["tables"]["puzzle_state"] == []

    restored = http.post("/api/import", json=snapshot)
    assert restored.status_code == 200
    assert http.get("/api/export").json()["tables"]["puzzle_state"] == snapshot["tables"]["puzzle_state"]

    # Malformed import fails with 400 and preserves existing progress.
    assert http.post("/api/import", json={"tables": []}).status_code == 400
    assert http.get("/api/export").json()["tables"]["puzzle_state"] == snapshot["tables"]["puzzle_state"]


def test_legacy_export_import_migrates_old_pack_keys(state_dir):
    with TestClient(app) as client:
        legacy_payload = {
            "version": 1,
            "tables": {
                "puzzle_state": [
                    {
                        "puzzle_id": "8cHLj",
                        "pack": "p1",
                        "track": "castling",
                        "attempts": 1,
                        "solved": 1,
                        "last_seen_at": "2026-01-01T00:00:00+00:00",
                    }
                ],
                "attempts": [],
                "sessions": [],
                "rating_history": [],
                "meta": [{"key": "user_rating", "value": "1520"}],
                "phase0_learn_progress": [],
            },
        }
        res = client.post("/api/import", json=legacy_payload)
        assert res.status_code == 200
        exported = client.get("/api/export").json()
        assert exported["tables"]["puzzle_state"][0]["pack"] == "p2_1"


# ------------------------------------------------------------------ Admin curation


def test_admin_filters_and_enable_admin_gate(http, state_dir, monkeypatch):
    assert http.get("/admin/puzzles?pack=&track=&status=all&q=&rating_min=&rating_max=").status_code == 200
    filtered = http.get("/admin/puzzles?pack=p2_1&track=mate_in_1&status=all&q=&rating_min=1400&rating_max=1800")
    assert filtered.status_code == 200
    assert http.get("/admin/puzzles?rating_min=abc").status_code == 400
    pid = http.get("/api/deck", params={"pack": "p2_1", "track": "mate_in_1"}).json()["items"][0]["id"]
    detail = http.get(f"/admin/puzzle/{pid}", params={"back": "/admin/puzzles?pack=p2_1&page=2"})
    assert detail.status_code == 200 and "/admin/puzzles?pack=p2_1&amp;page=2" in detail.text

    monkeypatch.setenv("ENABLE_ADMIN", "false")
    with TestClient(app) as client:
        assert client.get("/admin").status_code == 404
        assert client.get("/admin/puzzles").status_code == 404
        assert client.get("/admin/phase1").status_code == 404
        assert 'href="/admin"' not in client.get("/").text


def test_admin_custom_swap_note_and_restore(state_dir):
    with TestClient(app) as client:
        target_id = client.get("/api/deck", params={"pack": "p3_2", "set": 1}).json()["items"][0]["id"]
        board = chess.Board("6k1/5ppp/8/8/8/8/5Q2/4R1K1 b - - 0 1")
        board.push_uci("g8h8")

        swapped = client.post(
            "/api/admin/custom",
            json={"puzzle_id": target_id, "fen": board.fen(), "moves": "e1e8", "rating": 1550},
        )
        assert swapped.status_code == 200
        new_id = swapped.json()["redirect"].rsplit("/", 1)[-1]
        assert new_id in {i["id"] for i in client.get("/api/deck", params={"pack": "p3_2", "set": 1}).json()["items"]}

        note = client.post("/api/admin/note", json={"puzzle_id": new_id, "before": "Look at back rank", "after": "Mate"})
        assert note.status_code == 200
        assert client.get(f"/api/puzzle/{new_id}").json()["puzzle"]["note_before"] == "Look at back rank"

        restored = client.post("/api/admin/restore", json={"puzzle_id": new_id})
        assert restored.status_code == 200
        assert target_id in {i["id"] for i in client.get("/api/deck", params={"pack": "p3_2", "set": 1}).json()["items"]}


def test_replaced_puzzle_progress_excludes_retired_slot_and_preserves_rating(state_dir):
    with TestClient(app) as client:
        items = client.get("/api/deck", params={"pack": "p3_2", "set": 1}).json()["items"]
        target_id = items[0]["id"]
        ghost_id = items[1]["id"]
        sol = client.get("/api/solution", params={"puzzle_id": target_id, "ply": 0}).json()["moves"]
        for ply in range(0, len(sol), 2):
            client.post("/api/attempt", json={"puzzle_id": target_id, "uci": sol[ply]["uci"], "ply": ply})
        client.post("/api/finish", json={"puzzle_id": ghost_id, "result": "revealed"})

        rating_after_first = progress.user_rating()
        assert rating_after_first != 1500
        dash_before = progress.dashboard(client.app.state.pack_totals)
        assert dash_before["per_pack"]["p3_2"]["solved"] == 1
        assert dash_before["mistakes"] == 1

        # Swap both puzzles out; solved/failure counts drop to 0 while Elo stays preserved.
        b1 = chess.Board("6k1/5ppp/8/8/Q7/8/8/4R1K1 b - - 0 1")
        b1.push_uci("g8h8")
        r1 = client.post("/api/admin/custom", json={"puzzle_id": target_id, "fen": b1.fen(), "moves": "a4e8", "rating": 1500})
        assert r1.status_code == 200
        new_id = r1.json()["redirect"].rsplit("/", 1)[-1]

        b2 = chess.Board("6k1/5ppp/8/8/R7/8/8/4Q1K1 b - - 0 1")
        b2.push_uci("g8h8")
        r2 = client.post("/api/admin/custom", json={"puzzle_id": ghost_id, "fen": b2.fen(), "moves": "a4a8", "rating": 1600})
        assert r2.status_code == 200

        dash_mid = progress.dashboard(client.app.state.pack_totals)
        assert dash_mid["per_pack"]["p3_2"]["solved"] == 0
        assert dash_mid["mistakes"] == 0
        assert progress.user_rating() == rating_after_first
        assert ghost_id not in {i["id"] for i in client.get("/api/deck", params={"mode": "mistakes"}).json()["items"]}
        assert ghost_id not in client.get("/review").text

        # Solving the replacement counts as 1 (never 2).
        client.post("/api/attempt", json={"puzzle_id": new_id, "uci": "a4e8", "ply": 0})
        dash_after = progress.dashboard(client.app.state.pack_totals)
        assert dash_after["per_pack"]["p3_2"]["solved"] == 1


def test_admin_phase1_lists_exercises(http):
    resp = http.get("/admin/phase1/mate_in_1")
    assert resp.status_code == 200
    assert "Exercises (5)" in resp.text and "Review / replace" in resp.text


def test_admin_phase1_exercise_swap_and_restore(state_dir):
    with TestClient(app) as client:
        html = client.get("/phase1/mate_in_1").text
        payload = re.search(
            r'<script id="phase1-chapter-data" type="application/json">(.*?)</script>',
            html,
            re.DOTALL,
        )
        ex_id = json.loads(payload.group(1))["examples"][0]["id"]
        board = chess.Board("6k1/5ppp/8/8/Q7/8/8/4R1K1 b - - 0 1")
        board.push_uci("g8h8")

        swapped = client.post(
            "/api/admin/custom",
            json={"puzzle_id": ex_id, "fen": board.fen(), "moves": "a4e8", "rating": 900},
        )
        assert swapped.status_code == 200
        new_id = swapped.json()["redirect"].rsplit("/", 1)[-1]
        assert new_id in client.get("/phase1/mate_in_1").text

        restored = client.post("/api/admin/restore", json={"puzzle_id": new_id})
        assert restored.status_code == 200
        assert ex_id in client.get("/phase1/mate_in_1").text


def test_bake_admin_persists_swap_and_note_into_pack_json(state_dir, tmp_path):
    temp_pack = tmp_path / "phase3_2.json"
    temp_pack.write_text(PACK_FILES["p3_2"].read_text(encoding="utf-8"), encoding="utf-8")

    with TestClient(app) as client:
        target_id = client.get("/api/deck", params={"pack": "p3_2", "set": 1}).json()["items"][0]["id"]
        board = chess.Board("6k1/5ppp/8/8/Q7/8/8/4R1K1 b - - 0 1")
        board.push_uci("g8h8")

        swapped = client.post(
            "/api/admin/custom",
            json={"puzzle_id": target_id, "fen": board.fen(), "moves": "a4e8", "rating": 1520},
        )
        new_id = swapped.json()["redirect"].rsplit("/", 1)[-1]
        client.post("/api/admin/note", json={"puzzle_id": new_id, "before": "Look for mate", "after": "Back rank"})

        summary = bake_admin_to_packs(pack_paths={"p3_2": temp_pack}, learn_path=tmp_path / "none.json")
        assert summary["swaps"] == 1 and summary["notes"] == 1
        assert summary["files"] == ["phase3_2.json"]

        baked = json.loads(temp_pack.read_text(encoding="utf-8"))
        matched = [p for p in baked["puzzles"] if p["id"] == new_id]
        assert len(matched) == 1
        assert matched[0]["note_before"] == "Look for mate"
        assert matched[0]["note_after"] == "Back rank"
        assert "slot_id" not in matched[0]
        assert client.get("/api/admin/state").json()["swaps"] == {}


# ------------------------------------------------------------------ static build


def test_static_build_excludes_admin_and_respects_disabled_feature(tmp_path, monkeypatch):
    out_on = tmp_path / "dist_on"
    summary = build_static(out_on, base_path="/chess-tactics-player")
    assert summary["pages"] >= 14
    assert not (out_on / "admin").exists()
    for pack in ("p1_tagged", "p1_mixed", "p2_1", "p3_1", "p3_2", "p3_3"):
        assert (out_on / f"data/packs/{pack}.json").exists(), pack
    for sub in (1, 2, 3):
        page = (out_on / f"phase3/{sub}/index.html").read_text(encoding="utf-8")
        if sub in (2, 3):
            assert ">Starter Set</span>" in page
            assert 'data-p3-set="1" data-count="3"' in page
            assert 'data-p3-set="123" data-count="9"' in page
    meta = json.loads((out_on / "data/meta.json").read_text(encoding="utf-8"))
    training = json.loads((out_on / "data/training.json").read_text(encoding="utf-8"))
    assert meta["version"] == training["version"]
    assert len(meta["version"]) == 12
    assert len(training["puzzles"]) == sum(training["totals"].values())
    assert "active_ids" not in meta
    assert "track_meta" not in meta
    assert "phase1_summary" not in meta
    assert len(meta["active_example_ids"]) == 65
    assert not (out_on / "prealignment").exists()
    assert not (out_on / "data/packs/pre.json").exists()


def test_js_packs_matches_python_packs():
    """Guard against drift between app/domain/packs.py and app/static/js/packs.js."""
    from pathlib import Path
    from app.domain import packs
    from app.progress import rating

    js = (Path(__file__).resolve().parents[1] / "app/static/js/packs.js").read_text(encoding="utf-8")

    def _js_set(name: str) -> set[str]:
        m = re.search(rf"export const {name} = new Set\(\[(.*?)\]\);", js, re.DOTALL)
        assert m, f"Missing {name} in packs.js"
        return set(re.findall(r'"([^"]+)"', m.group(1)))

    def _js_obj(name: str) -> dict[str, str]:
        m = re.search(rf"export const {name} = \{{(.*?)\}};", js, re.DOTALL)
        assert m, f"Missing {name} in packs.js"
        return dict(re.findall(r'^\s*(\w+):\s*"([^"]+)",?\s*$', m.group(1), re.MULTILINE))

    def _js_num(name: str) -> int:
        m = re.search(rf"export const {name} = (\d+);", js)
        assert m, f"Missing {name} in packs.js"
        return int(m.group(1))

    assert _js_num("K_FACTOR") == rating.K_FACTOR
    assert _js_num("K_FACTOR_P2") == rating.K_FACTOR_P2
    assert _js_num("START_RATING") == rating.START_RATING
    assert _js_obj("LEGACY_PACK_MAP") == packs.LEGACY_PACK_MAP
    assert _js_obj("PACK_TITLES") == packs.PACK_TITLES
    assert _js_obj("PACK_SUBTITLES") == packs.PACK_SUBTITLES
    assert _js_obj("PACK_CODES") == packs.PACK_CODES
    assert _js_set("SET_PACKS") == set(packs.SET_PACKS)
    assert _js_set("THEMES_VISIBLE") == set(packs._THEMES_VISIBLE)
    assert _js_set("RATING_HIDDEN") == set(packs._RATING_HIDDEN)


def test_content_endpoints_and_prepared_commit_conflicts(http):
    # E1: narrow content endpoints mirror static catalog and reject unknown packs.
    cat = http.get("/api/content/catalog")
    assert cat.status_code == 200
    cat_data = cat.json()
    assert len(cat_data["version"]) == 12
    assert len(cat_data["puzzles"]) == sum(cat_data["totals"].values())

    p2 = http.get("/api/content/pack/p2_1")
    assert p2.status_code == 200
    assert len(p2.json()["entries"]) == cat_data["totals"]["p2_1"]
    assert "moves" in p2.json()["entries"][0]
    assert http.get("/api/content/pack/does_not_exist").status_code == 404
    assert http.get("/api/content/phase1").status_code == 200
    assert http.get("/api/content/trial-pools").status_code == 200

    # E4/E5: atomic prepared commit persists collection + state + rating together.
    http.post("/api/reset", json={"confirm": "RESET"})
    good_col = {
        "key": "p2_1:fork",
        "revision": 0,
        "data": {
            "title": "Fork",
            "count": 0,
            "history": [],
            "lifetime_ms": 4000,
        },
    }
    good_state = {
        "puzzle_id": "e_test_1",
        "pack": "p2_1",
        "track": "fork",
        "status": "solved",
        "first_result": "solved",
        "first_time_ms": 4000,
        "latest_time_ms": 4000,
        "times_failed": 0,
        "last_solved_at": "2026-01-01T00:00:00+00:00",
        "last_played_at": "2026-01-01T00:00:00+00:00",
        "recovery_count": 0,
    }
    r = http.post("/api/commit", json={
        "changes": [good_col],
        "puzzle_state": good_state,
        "expected_rating": 1500,
        "rating_after": 1501,
        "rating_delta": 1,
        "puzzle_rating": 1500,
        "now": "2026-01-01T00:00:00+00:00",
    })
    assert r.status_code == 200
    assert r.json()["rating_after"] == 1501

    # Simultaneous write to a DIFFERENT collection sharing the same rating must 409.
    other_col = {
        "key": "p3_2:1",
        "revision": 0,
        "data": {"title": "Set 1", "count": 0, "history": [], "lifetime_ms": 2000},
    }
    conflict = http.post("/api/commit", json={
        "changes": [other_col],
        "expected_rating": 1500,  # stale: rating is now 1501
        "rating_after": 1512,
        "rating_delta": 12,
    })
    assert conflict.status_code == 409
    # Verify rollback: other_col was NOT inserted.
    keys = [c["key"] for c in http.get("/api/collections").json()]
    assert "p3_2:1" not in keys

    # Unknown field, bool-as-int, and solved > total must 400.
    assert http.post("/api/commit", json={"unexpected": True}).status_code == 400
    bad_bool = {**good_state, "times_failed": True}
    assert http.post("/api/commit", json={"puzzle_state": bad_bool}).status_code == 400
    bad_col = {
        "key": "p3_2:2",
        "revision": 0,
        "data": {
            "title": "Bad",
            "count": 1,
            "lifetime_ms": 1000,
            "history": [{
                "number": 1, "total": 2, "solved": 3, "elapsed_ms": 1000,
                "completed_at": "2026-01-01T00:00:00+00:00",
            }],
        },
    }
    assert http.post("/api/commit", json={"changes": [bad_col]}).status_code == 400
    http.post("/api/reset", json={"confirm": "RESET"})

