"""Optional real-browser smoke tests (skipped by default; run with `pytest -m browser`).

Requires Playwright (`playwright` + Chromium). Intentionally checks only core
user-visible behaviour (board renders, pieces load, moves capture, hint/next work)
without coupling to CSS details or internal JS symbols.
"""
from __future__ import annotations

import http.server
import socket
import threading

import chess
import pytest

from scripts.build_static import build_static

pytestmark = pytest.mark.browser


@pytest.fixture(scope="module")
def browser_page(live_server):
    pw_api = pytest.importorskip("playwright.sync_api")
    with pw_api.sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page(viewport={"width": 1280, "height": 900})
        yield page
        browser.close()


def _track_errors(page) -> list[str]:
    errors: list[str] = []
    page.on("pageerror", lambda exc: errors.append(f"pageerror: {exc}"))
    page.on(
        "console",
        lambda msg: errors.append(f"console.{msg.type}: {msg.text}")
        if msg.type == "error"
        else None,
    )
    return errors


def _click_move(page, uci: str) -> None:
    page.locator(f'#board [data-square="{uci[:2]}"]').first.click()
    page.locator(f'#board [data-square="{uci[2:4]}"]').first.click()


def test_board_renders_pieces_load_and_moves_are_captured(browser_page, live_server, http):
    page = browser_page
    errors = _track_errors(page)

    with page.expect_response(lambda r: "/api/puzzle/" in r.url and r.status == 200) as p_resp:
        page.goto(f"{live_server}/play?pack=p2_1&track=mate_in_1")
    puzzle = p_resp.value.json()["puzzle"]
    puzzle_id = puzzle["id"]

    svg = page.locator("#board svg.cm-chessboard")
    svg.wait_for(state="visible", timeout=10000)
    box = svg.bounding_box()
    assert box is not None and box["width"] > 200 and box["height"] > 200

    pieces = page.locator("#board svg.cm-chessboard .pieces use, #board svg.cm-chessboard [data-piece]")
    assert pieces.count() >= 2

    moves = http.get("/api/solution", params={"puzzle_id": puzzle_id, "ply": 0}).json()["moves"]
    expected_uci = moves[0]["uci"]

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

    with page.expect_response(lambda r: "/api/attempt" in r.url and r.status == 200):
        _click_move(page, wrong_uci)
    page.locator("#feedback").filter(has_text="Not the best move").wait_for(timeout=5000)
    page.wait_for_timeout(150)
    assert page.locator("#next-btn").is_hidden()

    # Play the solution move(s) on the board (handling promotion dialog if needed)
    for ply in range(0, len(moves), 2):
        uci = moves[ply]["uci"]
        with page.expect_response(lambda r: "/api/attempt" in r.url and r.status == 200):
            _click_move(page, uci)
            if len(uci) == 5:
                promo = page.locator(f'#promotion [data-promo="{uci[4]}"]')
                if promo.is_visible():
                    promo.click()
        if ply + 2 < len(moves):
            page.locator("#feedback").filter(has_text="Your move.").wait_for(timeout=5000)
            page.wait_for_timeout(150)

    page.locator("#next-btn").wait_for(state="visible", timeout=10000)
    assert page.locator("#turn-bar #next-btn").is_visible()

    # Clicking Next loads the next puzzle
    with page.expect_response(lambda r: "/api/puzzle/" in r.url and r.status == 200) as next_resp:
        page.locator("#next-btn").click()
    assert next_resp.value.json()["puzzle"]["id"] != puzzle_id
    assert not errors, errors


def test_hint_button_and_phase0_board_render(browser_page, live_server):
    page = browser_page
    errors = _track_errors(page)

    page.goto(f"{live_server}/play?pack=p3_2&set=1")
    page.locator("#board svg.cm-chessboard").wait_for(state="visible", timeout=10000)
    with page.expect_response(lambda r: "/api/hint" in r.url and r.status == 200):
        page.locator("#hint-btn").click()

    page.goto(f"{live_server}/phase1/mate_in_1")
    page.locator("svg.cm-chessboard").first.wait_for(state="visible", timeout=10000)
    assert page.locator("svg.cm-chessboard .pieces use, svg.cm-chessboard [data-piece]").count() >= 2
    assert not errors, errors


def test_static_dist_bundle_renders_and_captures_move(browser_page, tmp_path):
    out_dir = tmp_path / "dist"
    build_static(out_dir)

    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]

    class _QuietHandler(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, directory=str(out_dir), **kwargs)

        def log_message(self, format, *args):  # noqa: A002
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", port), _QuietHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        base = f"http://127.0.0.1:{port}"
        page = browser_page
        errors = _track_errors(page)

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
    finally:
        server.shutdown()
        server.server_close()
