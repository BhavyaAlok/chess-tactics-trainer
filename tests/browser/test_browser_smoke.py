"""Optional real-browser smoke tests (skipped by default; run with `pytest -m browser`).

Requires Playwright (`playwright` + Chromium). Intentionally checks only core
user-visible behaviour (board renders, pieces load, moves capture, hint/next work)
without coupling to CSS details or internal JS symbols.
"""
from __future__ import annotations

import chess
import pytest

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
    assert page.locator("#turn-next-btn").is_visible()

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
