"""Safety tests for reorganizing, adding, or removing Part 1 chapters."""
from __future__ import annotations

import html
import re
from collections import defaultdict
from pathlib import Path

import chess
import pytest
from fastapi.testclient import TestClient

from app import admin_state, db
from app.data import store
from app.main import app
from tactics.build import _merge_curriculum
from tactics.config import PART1_MAX_SOLVER_MOVES, PART1_TOTAL, PART1_TRACKS, Track
from tactics.lichess import normalize_fen
from tactics.models import Puzzle
from tactics.sampling import Pool, select_track

PLAY_JS = Path(__file__).resolve().parents[1] / "app" / "static" / "js" / "play.js"
BOARD_UTILS_JS = Path(__file__).resolve().parents[1] / "app" / "static" / "js" / "board_utils.js"


def _js_track_labels() -> set[str]:
    text = PLAY_JS.read_text(encoding="utf-8")
    match = re.search(r"const TRACK_LABELS\s*=\s*\{(.*?)\};", text, re.DOTALL)
    assert match, "TRACK_LABELS object not found in app/static/js/play.js"
    return set(re.findall(r"^\s*([a-z0-9_]+)\s*:", match.group(1), re.MULTILINE))


def _make_puzzle(
    pid: str,
    rating: int,
    themes: tuple[str, ...],
    board_seed: int,
) -> Puzzle:
    # Build distinct legal 1-move positions by varying pawn placements on rank 2/7.
    board = chess.Board("4k3/8/8/8/8/8/8/4K2R w - - 0 1")
    a_file = board_seed % 6  # a..f
    rank_w = 1 + (board_seed // 6) % 4
    board.set_piece_at(chess.square(a_file, rank_w), chess.Piece(chess.PAWN, chess.WHITE))
    # Opponent setup move: Kh8 -> g8 (or e8 -> d8)
    start = chess.Board("4k3/8/8/8/8/8/8/4K2R b - - 0 1")
    start.set_piece_at(chess.square(a_file, rank_w), chess.Piece(chess.PAWN, chess.WHITE))
    setup = chess.Move.from_uci("e8d8")
    after_setup = start.copy()
    after_setup.push(setup)
    reply = chess.Move.from_uci("h1h8")
    assert reply in after_setup.legal_moves
    return Puzzle(
        id=pid,
        fen=start.fen(),
        moves=("e8d8", "h1h8"),
        rating=rating,
        rd=75,
        popularity=90,
        plays=200,
        themes=frozenset(themes),
        game_url="",
        opening_tags=(),
        daily_date="",
        start_fen=after_setup.fen(),
        solver_moves=("h1h8",),
        norm_fen=normalize_fen(after_setup.fen()),
    )


@pytest.fixture()
def isolated_client(tmp_path, monkeypatch):
    db.close()
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "progress.db")
    db._conn = None
    monkeypatch.setattr(admin_state, "PATH", tmp_path / "admin.json")
    admin_state._state = None
    store.load()
    with TestClient(app) as client:
        yield client
    admin_state.reset()
    store.load()
    db.close()


def test_part1_track_indices_and_store_ordering():
    store.load()
    entries = store.entries("p1")
    assert len(entries) == PART1_TOTAL

    by_track: dict[str, list[dict]] = defaultdict(list)
    for entry in entries:
        by_track[entry["track"]].append(entry)

    assert set(by_track) == {t.key for t in PART1_TRACKS}
    for track in PART1_TRACKS:
        items = by_track[track.key]
        assert len(items) == track.count
        ordered = store.ordered("p1", track.key)
        assert [p["track_index"] for p in ordered] == list(range(len(ordered)))
        ratings = [p["rating"] for p in ordered]
        assert ratings == sorted(ratings)

    all_ordered = store.ordered("p1", "all")
    assert len(all_ordered) == PART1_TOTAL
    assert [p["curriculum_index"] for p in all_ordered] == list(range(PART1_TOTAL))


def test_part1_display_order_and_backweighted_curve():
    expected_order = [
        ("mate_in_1", 50),
        ("mate_in_2", 150),
        ("fork", 150),
        ("pin_skewer_xray", 100),
        ("discovered", 50),
        ("deflection", 150),
        ("trapped_piece", 25),
        ("zwischenzug", 25),
        ("clearance_interference", 50),
        ("sacrifice", 50),
        ("attacking", 100),
        ("defensive", 50),
        ("zugzwang_quiet", 50),
    ]
    assert [(t.key, t.count) for t in PART1_TRACKS] == expected_order
    assert [(t["key"], t["count"]) for t in store.track_labels()] == expected_order

    store.load()
    by_track: dict[str, list[int]] = defaultdict(list)
    for entry in store.entries("p1"):
        by_track[entry["track"]].append(entry["rating"])

    # Every non-mate-in-1 track spans into 2100+ and packs more puzzles at
    # 1900+ than at 1200-1599 (sharper climb at the end).
    for key, ratings in by_track.items():
        if key == "mate_in_1":
            continue
        low = sum(1 for r in ratings if r < 1600)
        high = sum(1 for r in ratings if r >= 1900)
        assert high > low, f"{key}: expected more 1900+ ({high}) than <1600 ({low})"
    assert min(by_track["clearance_interference"]) >= 1500


def test_board_annotations_and_ui_themes_wired(isolated_client):
    play_html = isolated_client.get("/play?pack=p1&track=mate_in_1").text
    assert "arrows.css" in play_html
    assert "markers.css" in play_html
    assert "clear-arrows-btn" in play_html
    assert "nav-first" in play_html and "nav-prev" in play_html
    assert "browse-deck-head-btn" in play_html and "deck-jump-input" in play_html
    assert 'class="turn-banner"' in play_html
    assert "annotator: true" in PLAY_JS.read_text(encoding="utf-8")
    assert "RightClickAnnotator" in BOARD_UTILS_JS.read_text(encoding="utf-8")

    # Parts 2 & 3 stay hidden from main UI pages while backend routes remain intact.
    home_html = isolated_client.get("/").text
    assert 'href="/play?pack=p2"' not in home_html
    assert 'href="/play?pack=p3"' not in home_html
    assert 'quick-ui-theme' not in home_html

    for theme_name in ("dark", "light", "xp", "retro90s"):
        assert f"/static/css/themes/{theme_name}.css" in play_html
    assert "/static/css/base.css" in play_html


def test_part1_uses_low_k_factor_and_part2_uses_standard_k(isolated_client):
    p1 = store.entries("p1")[0]
    res1 = isolated_client.post(
        "/api/attempt",
        json={
            "puzzle_id": p1["id"],
            "uci": p1["moves"][1],
            "ply": 0,
            "elapsed_ms": 1500,
            "hints": 0,
            "wrong_moves": 0,
        },
    ).json()
    assert abs(res1["recorded"]["delta"]) <= 2

    p2 = next(
        p
        for p in store.entries("p2")
        if len(p["solver_moves"]) == 1 and 1500 <= p["rating"] <= 1650
    )
    res2 = isolated_client.post(
        "/api/attempt",
        json={
            "puzzle_id": p2["id"],
            "uci": p2["moves"][1],
            "ply": 0,
            "elapsed_ms": 1500,
            "hints": 0,
            "wrong_moves": 0,
        },
    ).json()
    assert abs(res2["recorded"]["delta"]) >= 8


def test_admin_notes_before_and_after_solve(isolated_client):
    p1 = next(p for p in store.entries("p1") if len(p["solver_moves"]) == 1)
    saved = isolated_client.post(
        "/api/admin/note",
        json={
            "puzzle_id": p1["id"],
            "before": "Look at undefended squares.",
            "after": "The queen was overloaded on both diagonals.",
        },
    )
    assert saved.status_code == 200

    # Pre-solve: before note is visible, after note stays hidden.
    pub = isolated_client.get(f"/api/puzzle/{p1['id']}").json()["puzzle"]
    assert pub["note_before"] == "Look at undefended squares."
    assert pub["note_after"] == ""

    # Admin page renders saved notes.
    admin_html = isolated_client.get(f"/admin/puzzle/{p1['id']}").text
    assert "Look at undefended squares." in admin_html
    assert "The queen was overloaded on both diagonals." in admin_html

    # Solving reveals note_after.
    solved = isolated_client.post(
        "/api/attempt",
        json={
            "puzzle_id": p1["id"],
            "uci": p1["moves"][1],
            "ply": 0,
            "elapsed_ms": 1000,
            "hints": 0,
            "wrong_moves": 0,
        },
    ).json()
    assert solved["note_after"] == "The queen was overloaded on both diagonals."


def test_non_admin_solved_review_and_deck_mode(isolated_client):
    p1 = next(p for p in store.entries("p1") if len(p["solver_moves"]) == 1)
    isolated_client.post(
        "/api/attempt",
        json={
            "puzzle_id": p1["id"],
            "uci": p1["moves"][1],
            "ply": 0,
            "elapsed_ms": 1800,
            "hints": 0,
            "wrong_moves": 0,
        },
    )
    solved_deck = isolated_client.get("/api/deck", params={"mode": "solved"})
    assert solved_deck.status_code == 200
    assert p1["id"] in {item["id"] for item in solved_deck.json()["items"]}

    review_html = isolated_client.get("/review").text
    assert p1["id"] in review_html
    assert "Replay" in review_html


def test_category_priority_analysis_and_page(isolated_client):
    from tactics.analysis import build_report, classify_priority

    # Priority prefers Mate in 1 over Attraction without double counting.
    assert classify_priority({"mateIn1", "attraction"}) == "mate_in_1"
    assert classify_priority({"kingsideAttack", "exposedKing"}) == "attacking"

    p1 = store.entries("p1")
    all_entries = [e for key in ("p1", "p2", "p3") for e in store.entries(key)]
    report = build_report(p1, all_entries)

    assert len(report["rows"]) == 13
    assert [r["key"] for r in report["rows"]].count("attacking") == 1
    assert sum(r["p1_priority"] for r in report["rows"]) + report["other"]["p1_priority"] == PART1_TOTAL
    assert report["other"]["p1_priority"] == 0
    assert (
        sum(r["all_packs_priority"] for r in report["rows"])
        + report["other"]["all_packs_priority"]
        == len(all_entries)
    )
    if report["totals"]["candidates"] is not None:
        assert (
            sum(r["candidates_priority"] for r in report["rows"])
            + report["other"]["candidates_priority"]
            == report["totals"]["candidates"]
        )

    resp = isolated_client.get("/analysis")
    assert resp.status_code == 200
    assert "Priority-exclusive puzzle counts" in resp.text
    assert "Attacking the king" in resp.text
    assert 'href="/analysis"' in isolated_client.get("/part1").text
    assert 'href="/analysis"' in isolated_client.get("/stats").text


def test_part1_chapters_wired_through_ui_api_and_js(isolated_client):
    js_labels = _js_track_labels()
    part1_html = html.unescape(isolated_client.get("/part1").text)

    for track in PART1_TRACKS:
        assert track.key in js_labels, f"{track.key} missing from play.js TRACK_LABELS"
        assert f"track={track.key}" in part1_html
        assert track.label in part1_html

        deck = isolated_client.get(
            "/api/deck", params={"pack": "p1", "track": track.key}
        )
        assert deck.status_code == 200
        body = deck.json()
        assert body["count"] == track.count
        assert all(item["track"] == track.key for item in body["items"])


def test_synthetic_track_reorg_add_and_remove():
    puzzles = []
    for i in range(12):
        puzzles.append(_make_puzzle(f"fork{i}", 1200 + i * 50, ("fork",), i))
    for i in range(12):
        puzzles.append(_make_puzzle(f"pin{i}", 1220 + i * 50, ("pin",), 24 + i))
    for i in range(12):
        puzzles.append(_make_puzzle(f"back{i}", 1240 + i * 50, ("backRankMate",), 48 + i))

    custom_tracks = (
        Track(key="back_rank", label="Back rank mate", count=4, themes=("backRankMate",), match="all", priority=1),
        Track(key="fork", label="Fork", count=5, themes=("fork",), match="all", priority=2),
        Track(key="pin", label="Pin", count=3, themes=("pin",), match="all", priority=3),
    )
    pool = Pool(puzzles)
    purity = frozenset(t for tr in custom_tracks for t in tr.themes)
    selected = []
    for tr in sorted(custom_tracks, key=lambda t: t.priority):
        picks, report = select_track(
            pool,
            tr,
            max_solver_moves=PART1_MAX_SOLVER_MOVES,
            purity_themes=purity,
        )
        assert report.selected == tr.count
        selected.extend(picks)

    _merge_curriculum(selected)
    assert len({s.puzzle.id for s in selected}) == 12
    assert sorted(s.curriculum_index for s in selected) == list(range(12))
    # Ratings in the merged curriculum should climb overall with track priority tie-breaking.
    by_track = defaultdict(list)
    for s in selected:
        by_track[s.track].append(s)
    for tr in custom_tracks:
        items = sorted(by_track[tr.key], key=lambda s: s.track_index)
        assert [s.track_index for s in items] == list(range(tr.count))
        assert [s.rating for s in items] == sorted(s.rating for s in items)


def test_app_survives_removed_chapter_and_orphan_progress(isolated_client):
    # Simulate historical progress referencing a removed Part 1 chapter / puzzle ID
    # and an orphaned pending puzzle in admin.json.
    db.record_completion(
        puzzle_id="removed_p1_id",
        pack="p1",
        track="removed_chapter",
        result="revealed",
        first_try=False,
        elapsed_ms=3200,
        hints=0,
        wrong_moves=1,
        ply=2,
        puzzle_rating=1500,
    )
    admin_state.set_pending("removed_p1_id", True)

    for path in ("/", "/part1", "/stats", "/review", "/admin", "/admin/puzzles"):
        resp = isolated_client.get(path)
        assert resp.status_code == 200, path

    mistakes = isolated_client.get("/api/deck", params={"mode": "mistakes"})
    assert mistakes.status_code == 200
    assert "removed_p1_id" not in {item["id"] for item in mistakes.json()["items"]}

    due = isolated_client.get("/api/deck", params={"mode": "due"})
    assert due.status_code == 200
    assert "removed_p1_id" not in {item["id"] for item in due.json()["items"]}
