"""Tests for Phase 0 packs, lesson diagrams, uniqueness, and unrated API flows."""
from __future__ import annotations

import json

import chess
import pytest
from fastapi.testclient import TestClient

from app import admin_phase0 as admin_phase0_mod, admin_state, data as data_mod, db
from app.data import store
from app.game import validate_move
from app.main import app
from tactics.config import (
    PACK_FILES,
    PART1_TRACKS,
    PHASE0_CHAPTERS_DIR,
    PHASE0_LEARN_FILE,
    PHASE0_PACK_FILES,
)
from tactics.lichess import normalize_fen


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    db.close()
    db.DB_PATH = tmp_path_factory.mktemp("phase0_progress") / "progress.db"
    db._conn = None
    admin_state.reset()
    store.load()
    with TestClient(app) as test_client:
        yield test_client
    db.close()


def test_phase0_packs_counts_and_zero_collisions():
    learn = json.loads(PHASE0_LEARN_FILE.read_text(encoding="utf-8"))
    tagged = json.loads(PHASE0_PACK_FILES["p0_tagged"].read_text(encoding="utf-8"))
    mixed = json.loads(PHASE0_PACK_FILES["p0_mixed"].read_text(encoding="utf-8"))

    chapters = learn["chapters"]
    assert [c["track"] for c in chapters] == [t.key for t in PART1_TRACKS]
    assert all(len(c["examples"]) == 5 for c in chapters)
    assert len(tagged["puzzles"]) == 50
    assert len(mixed["puzzles"]) == 100

    p123_ids: set[str] = set()
    p123_fens: set[str] = set()
    for path in PACK_FILES.values():
        data = json.loads(path.read_text(encoding="utf-8"))
        for p in data["puzzles"]:
            p123_ids.add(p["id"])
            p123_fens.add(normalize_fen(p["start_fen"]))

    p0_entries = (
        [ex for ch in chapters for ex in ch["examples"]]
        + tagged["puzzles"]
        + mixed["puzzles"]
    )
    p0_ids = [p["id"] for p in p0_entries]
    p0_fens = [normalize_fen(p["start_fen"]) for p in p0_entries]

    assert len(p0_ids) == 65 + 50 + 100
    assert len(set(p0_ids)) == len(p0_ids)
    assert len(set(p0_fens)) == len(p0_fens)
    assert not (set(p0_ids) & p123_ids)
    assert not (set(p0_fens) & p123_fens)


def test_phase0_ratings_and_legality():
    learn = json.loads(PHASE0_LEARN_FILE.read_text(encoding="utf-8"))
    tagged = json.loads(PHASE0_PACK_FILES["p0_tagged"].read_text(encoding="utf-8"))
    mixed = json.loads(PHASE0_PACK_FILES["p0_mixed"].read_text(encoding="utf-8"))

    # Every concept diagram in chapter lesson.json files replays legally with valid squares.
    for track in PART1_TRACKS:
        lesson = json.loads(
            (PHASE0_CHAPTERS_DIR / track.key / "lesson.json").read_text(encoding="utf-8")
        )
        for concept in lesson["concepts"]:
            board = chess.Board(concept["fen"])
            assert board.is_valid(), (track.key, concept["id"])
            for uci in concept["moves"]:
                move = chess.Move.from_uci(uci)
                assert move in board.legal_moves, (track.key, concept["id"], uci)
                board.push(move)
            for arrow in concept.get("arrows", []):
                chess.parse_square(arrow["from"])
                chess.parse_square(arrow["to"])
            for marker in concept.get("markers", []):
                chess.parse_square(marker["sq"])

    # Learn examples climb from ~800 to ~1900 and replay legally.
    for ch in learn["chapters"]:
        ratings = [ex["rating"] for ex in ch["examples"]]
        assert ratings == sorted(ratings)
        assert ratings[0] <= 950 and ratings[-1] >= 1750
        for ex in ch["examples"]:
            for idx, uci in enumerate(ex["solver_moves"]):
                res = validate_move(ex, uci, idx * 2)
                assert res["correct"]

    # Tagged check climbs monotonically within lenient 1000-1400 band.
    tagged_ratings = [p["rating"] for p in tagged["puzzles"]]
    assert tagged_ratings == sorted(tagged_ratings)
    assert min(tagged_ratings) >= 900 and max(tagged_ratings) <= 1500
    for p in tagged["puzzles"]:
        for idx, uci in enumerate(p["solver_moves"]):
            assert validate_move(p, uci, idx * 2)["correct"]

    # Untagged test stays within lenient 1000-1600 band and replays legally.
    mixed_ratings = [p["rating"] for p in mixed["puzzles"]]
    assert min(mixed_ratings) >= 900 and max(mixed_ratings) <= 1700
    assert mixed_ratings != sorted(mixed_ratings)
    for p in mixed["puzzles"]:
        for idx, uci in enumerate(p["solver_moves"]):
            assert validate_move(p, uci, idx * 2)["correct"]


def test_phase0_pages_and_unrated_flows(client):
    assert client.get("/phase0").status_code == 200
    for track in PART1_TRACKS:
        resp = client.get(f"/phase0/{track.key}")
        assert resp.status_code == 200, track.key
        assert track.label in resp.text

    assert client.get("/phase0/unknown_track").status_code == 404
    assert client.get("/play?pack=p0_tagged").status_code == 200
    assert client.get("/play?pack=p0_mixed").status_code == 200

    # Tagged check exposes track/themes/rating; mixed test hides them until solved.
    tagged_deck = client.get("/api/deck", params={"pack": "p0_tagged"}).json()
    assert tagged_deck["count"] == 50
    assert tagged_deck["items"][0]["rating"] is not None
    assert tagged_deck["items"][0]["themes"]

    mixed_deck = client.get("/api/deck", params={"pack": "p0_mixed"}).json()
    assert mixed_deck["count"] == 100
    assert all(i["rating"] is None and i["themes"] is None for i in mixed_deck["items"])

    mixed_pub = client.get(f"/api/puzzle/{mixed_deck['items'][0]['id']}").json()["puzzle"]
    assert mixed_pub["rating"] is None and mixed_pub["themes"] is None

    # Learn example completion marks progress without touching Elo.
    rating_before = db.user_rating()
    ex = store.phase0_chapter("mate_in_1")["examples"][0]
    hint = client.get("/api/phase0/hint", params={"example_id": ex["id"], "ply": 0}).json()
    assert hint["from"] and hint["to"]

    attempt = client.post(
        "/api/phase0/attempt",
        json={"example_id": ex["id"], "uci": ex["moves"][1], "ply": 0},
    ).json()
    assert attempt["completed"] is True
    assert attempt["arrows"]
    assert db.user_rating() == rating_before
    assert ex["id"] in db.phase0_completed_map().get("mate_in_1", set())

    # Solving/missing in p0_tagged and p0_mixed also leaves Elo unchanged.
    p0_puz = next(
        store.get(i["id"])
        for i in tagged_deck["items"]
        if len(store.get(i["id"])["solver_moves"]) == 1
    )
    res = client.post(
        "/api/attempt",
        json={
            "puzzle_id": p0_puz["id"],
            "uci": p0_puz["moves"][1],
            "ply": 0,
            "elapsed_ms": 1500,
            "hints": 0,
            "wrong_moves": 0,
        },
    ).json()
    assert res["recorded"]["delta"] == 0
    assert db.user_rating() == rating_before


def test_phase0_admin_review_and_per_chapter_edits(tmp_path, monkeypatch):
    # Copy chapter lesson.json files into an isolated temp chapters directory.
    temp_chapters = tmp_path / "chapters"
    for track in PART1_TRACKS:
        src = PHASE0_CHAPTERS_DIR / track.key / "lesson.json"
        assert src.exists(), track.key
        dst_dir = temp_chapters / track.key
        dst_dir.mkdir(parents=True, exist_ok=True)
        (dst_dir / "lesson.json").write_text(src.read_text(encoding="utf-8"), encoding="utf-8")
    (temp_chapters / "fork" / "notes.md").write_text("Test note for fork", encoding="utf-8")

    monkeypatch.setattr(data_mod, "PHASE0_CHAPTERS_DIR", temp_chapters)
    monkeypatch.setattr(admin_phase0_mod, "PHASE0_CHAPTERS_DIR", temp_chapters)
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "phase0_admin.db")
    db.close()
    db._conn = None
    store.load()

    with TestClient(app) as c:
        assert c.get("/admin/phase0").status_code == 200
        fork_page = c.get("/admin/phase0/fork")
        assert fork_page.status_code == 200
        assert "Test note for fork" in fork_page.text

        # Invalid FEN or illegal move must be rejected.
        bad_fen = c.post(
            "/api/admin/phase0/fork/concept",
            json={"title": "Bad", "fen": "not-a-fen", "moves": "e2e4"},
        )
        assert bad_fen.status_code == 400
        bad_move = c.post(
            "/api/admin/phase0/fork/concept",
            json={
                "title": "Bad move",
                "fen": "4k3/8/8/8/8/8/8/4K3 w - - 0 1",
                "moves": "Qd8+",
            },
        )
        assert bad_move.status_code == 400

        # Valid concept creation with SAN move + approval persists to temp lesson.json.
        saved = c.post(
            "/api/admin/phase0/fork/concept",
            json={
                "title": "Royal fork test",
                "status": "approved",
                "summary": "Knight forks king and rook.",
                "bullets": ["Check targets on same color."],
                "fen": "r3k3/8/8/1N6/8/8/8/4K3 w - - 0 1",
                "moves": "Nc7+",
                "caption": "1. Nc7+ wins the rook.",
                "arrows": [{"from": "b5", "to": "c7", "kind": "success"}],
                "markers": [{"sq": "e8", "kind": "frameDanger"}],
            },
        )
        assert saved.status_code == 200
        concept = saved.json()["concept"]
        assert concept["moves"] == ["b5c7"]
        assert concept["status"] == "approved"

        on_disk = json.loads((temp_chapters / "fork" / "lesson.json").read_text(encoding="utf-8"))
        assert any(item["id"] == concept["id"] and item["status"] == "approved" for item in on_disk["concepts"])

        # Delete the added test concept cleanly.
        deleted = c.post("/api/admin/phase0/fork/concept/delete", json={"id": concept["id"]})
        assert deleted.status_code == 200
    db.close()
