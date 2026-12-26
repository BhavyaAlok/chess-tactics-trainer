"""Optional real-browser smoke tests (skipped by default; run with `pytest -m browser`).

Requires Playwright (`playwright` + Chromium). Intentionally checks only core
user-visible behaviour (board renders, pieces load, moves capture, hint/next work)
without coupling to CSS details or internal JS symbols.
"""
from __future__ import annotations

import chess
import pytest

from tests.browser._helpers import click_2d_move, serve_static, track_errors

pytestmark = pytest.mark.browser


@pytest.fixture(scope="module")
def browser_page(live_server):
    pw_api = pytest.importorskip("playwright.sync_api")
    with pw_api.sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page(viewport={"width": 1280, "height": 900})
        yield page
        browser.close()


def test_board_renders_pieces_load_and_moves_are_captured(browser_page, live_server, http):
    page = browser_page
    errors = track_errors(page)
    legacy_calls = []
    page.on("request", lambda r: legacy_calls.append(r.url) if any(
        p in r.url for p in ("/api/puzzle/", "/api/attempt", "/api/hint", "/api/solution")
    ) else None)

    page.goto(f"{live_server}/play?pack=p2_1&track=mate_in_1")
    svg = page.locator("#board svg.cm-chessboard")
    svg.wait_for(state="visible", timeout=10000)
    page.locator("#feedback").filter(has_text="Your move.").wait_for(timeout=5000)
    box = svg.bounding_box()
    assert box is not None and box["width"] > 200 and box["height"] > 200

    pieces = page.locator("#board svg.cm-chessboard .pieces use, #board svg.cm-chessboard [data-piece]")
    assert pieces.count() >= 2

    pack_entries = http.get("/api/content/pack/p2_1").json()["entries"]
    mate1 = sorted([e for e in pack_entries if e.get("track") == "mate_in_1"], key=lambda e: e.get("track_index", 0))
    puzzle = mate1[0]
    puzzle_id = puzzle["id"]
    solver_line = puzzle["moves"][1:]
    expected_uci = solver_line[0]

    # Pick a legal non-mating wrong move and verify it does not solve the puzzle
    board = chess.Board(puzzle["start_fen"])
    wrong_uci = None
    for mv in board.legal_moves:
        if mv.uci() == expected_uci:
            continue
        board.push(mv)
        is_mate = board.is_checkmate()
        board.pop()
        if not is_mate:
            wrong_uci = mv.uci()
            break
    assert wrong_uci is not None

    with page.expect_response(lambda r: "/api/commit" in r.url and r.status == 200):
        click_2d_move(page, wrong_uci)
    page.locator("#feedback").filter(has_text="Not the best move").wait_for(timeout=5000)
    page.wait_for_timeout(150)
    assert page.locator("#next-btn").is_hidden()

    # Play the solution move(s) on the board (handling promotion dialog if needed)
    for ply in range(0, len(solver_line), 2):
        uci = solver_line[ply]
        click_2d_move(page, uci)
        if ply + 2 < len(solver_line):
            page.locator("#feedback").filter(has_text="Your move.").wait_for(timeout=5000)
            page.wait_for_timeout(150)

    page.locator("#next-btn").wait_for(state="visible", timeout=10000)
    assert page.locator("#turn-bar #next-btn").is_visible()

    # Clicking Next loads the next puzzle client-side without /api/puzzle/.
    page.locator("#next-btn").click()
    page.locator("#play-count").filter(has_text="2 /").wait_for(timeout=5000)
    assert not legacy_calls, f"Unexpected legacy gameplay API calls: {legacy_calls}"
    http.post("/api/reset", json={"confirm": "RESET"}).raise_for_status()
    assert not errors, errors


def test_hint_and_phase1_example_reset(browser_page, live_server, http):
    page = browser_page
    errors = track_errors(page)

    page.goto(f"{live_server}/play?pack=p3_2&set=1")
    page.locator("#board svg.cm-chessboard").wait_for(state="visible", timeout=10000)
    page.locator("#feedback").filter(has_text="Your move.").wait_for(timeout=5000)
    with page.expect_response(lambda r: "/api/commit" in r.url and r.status == 200):
        page.locator("#hint-btn").click()
    page.locator("#feedback").filter(has_text="puzzle failed").wait_for(timeout=5000)

    page.goto(f"{live_server}/phase1/mate_in_1")
    card = page.locator("#example-1")
    card.locator("svg.cm-chessboard").wait_for(state="visible")
    example_id = card.get_attribute("data-ex-id")
    ch_examples = http.get("/api/content/phase1").json()["mate_in_1"]["examples"]
    ex = next(e for e in ch_examples if e["id"] == example_id)
    first_uci = ex["moves"][1]
    for attempt in range(2):
        if attempt:
            card.get_by_role("button", name="Reset").click()
            card.locator(".feedback.info").wait_for()
        click_2d_move(page, first_uci, board="#ex-board-0", promotion="#ex-promo-0")
        card.locator(".feedback.ok").wait_for(timeout=5000)
        assert "is-done" in card.get_attribute("class").split()
    http.post("/api/reset", json={"confirm": "RESET"}).raise_for_status()
    assert not errors, errors


def test_admin_move_navigation_and_lesson_editor(browser_page, live_server, http):
    page = browser_page
    errors = track_errors(page)
    pack_entries = http.get("/api/content/pack/p2_1").json()["entries"]
    puzzle = next(e for e in pack_entries if e.get("track") == "mate_in_1")
    page.goto(f"{live_server}/admin/puzzle/{puzzle['id']}")
    page.locator("#step-next").click()
    assert page.locator("#step-label").inner_text().startswith("Move 1 /")
    page.locator("#step-first").click()
    assert page.locator("#step-label").inner_text() == "Start"

    # Exercise the save handler without writing a real chapter file.
    page.goto(f"{live_server}/admin/phase1/mate_in_1")
    page.locator("#add-concept-btn").click()
    editor = page.locator(".js-lichess-edit").last
    assert editor.get_attribute("href").startswith("https://lichess.org/editor/")
    endpoint = "**/api/admin/phase1/mate_in_1/theory"
    page.route(endpoint, lambda route: route.fulfill(json={"ok": True}))
    try:
        page.locator("#theory-form button").click()
        page.locator("#toast").filter(has_text="Theory saved").wait_for(timeout=5000)
    finally:
        page.unroute(endpoint)
    assert not errors, errors


def test_static_dist_bundle_renders_and_captures_move(browser_page, tmp_path):
    with serve_static(tmp_path / "dist", base_path="") as base:
        page = browser_page
        errors = track_errors(page)

        page.goto(f"{base}/")
        page.locator("[data-home-card='phase3']").wait_for(state="visible", timeout=10000)
        page.goto(f"{base}/phase3/2/")
        page.locator(".tr-band summary").first.click()
        page.locator("[data-p3-set='1']").wait_for(state="visible", timeout=10000)

        page.goto(f"{base}/play/?pack=p2_1&track=mate_in_1")
        pieces = page.locator("#board svg.cm-chessboard .pieces use, #board svg.cm-chessboard [data-piece]")
        pieces.first.wait_for(state="visible", timeout=10000)
        assert pieces.count() >= 2

        # Retired puzzle IDs in localStorage must not create ghost due/mistake counts.
        page.evaluate(
            """() => localStorage.setItem('ctp.progress.v1', JSON.stringify({
                version: 1,
                tables: {
                    puzzle_state: [{
                        puzzle_id: 'RETIRED_GHOST', pack: 'p3_2', attempts: 1, wrong: 1,
                        solved: 0, revealed: 1, due_at: '2020-01-01T00:00:00+00:00',
                        last_seen_at: '2020-01-01T00:00:00+00:00', box: 1, total_time_ms: 0
                    }],
                    attempts: [], sessions: [], rating_history: [], meta: [], phase0_learn_progress: []
                }
            }))"""
        )
        page.goto(f"{base}/review/")
        assert page.locator("#rev-stat-mistakes").inner_text() == "0"
        assert page.locator("#rev-stat-due").count() == 0
        assert not errors, errors
