"""End-to-end browser coverage across local FastAPI and static subpath builds.

Catches runtime JS errors (pageerror / console.error / HTTP >= 400) across:
- every main route
- full 2D solve & persistence loop on the static GitHub Pages bundle
- opt-in 3D board loading, piece meshes, pointer moves, and learning 2D lock
- mobile viewport sanity check on /play and /visualize/play
"""
from __future__ import annotations

import chess
import pytest

from tests.browser._helpers import (
    WEBGL_ARGS,
    click_2d_move,
    seed_settings,
    serve_static,
    track_errors,
)

pytestmark = pytest.mark.browser

COMMON_ROUTES = [
    "/",
    "/phase1",
    "/phase1/chapters",
    "/phase1/mate_in_1",
    "/phase2",
    "/phase3",
    "/phase3/1",
    "/phase3/2",
    "/phase3/3",
    "/visualize",
    "/visualize/0",
    "/visualize/1",
    "/visualize/2",
    "/review",
    "/stats",
    "/analysis",
    "/settings",
]

LOCAL_ONLY_ROUTES = [
    "/admin",
    "/admin/phase1",
]


@pytest.fixture(params=["local", "static"])
def runtime(request, tmp_path, live_server):
    if request.param == "local":
        yield live_server, "local"
        return
    with serve_static(tmp_path, base_path="/tactics") as base:
        yield base, "static"


def _url(base: str, mode: str, path: str, query: str = "") -> str:
    if mode == "static" and path != "/" and not path.endswith("/"):
        path = path + "/"
    return f"{base}{path}{query}"


def test_all_routes_render_without_errors(runtime):
    base, mode = runtime
    pw_api = pytest.importorskip("playwright.sync_api")
    routes = COMMON_ROUTES + (LOCAL_ONLY_ROUTES if mode == "local" else [])
    with pw_api.sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page(viewport={"width": 1280, "height": 900})
        page.set_default_timeout(10000)
        errors = track_errors(page)

        for route in routes:
            page.goto(_url(base, mode, route), wait_until="networkidle")
            text = page.locator("main").inner_text().strip()
            assert len(text) > 10, f"Empty <main> on {route} ({mode})"

        browser.close()
    assert not errors, f"{mode} route errors: {errors}"


def test_static_full_2d_solve_and_persistence(tmp_path):
    pw_api = pytest.importorskip("playwright.sync_api")
    with serve_static(tmp_path, base_path="/tactics") as base:
        with pw_api.sync_playwright() as pw:
            browser = pw.chromium.launch()
            page = browser.new_page(viewport={"width": 1280, "height": 900})
            page.set_default_timeout(10000)
            errors = track_errors(page)

            # Solve a multi-move set puzzle (p3_2 set 1) and verify wrong-move retry + persistence.
            page.goto(f"{base}/play/?pack=p3_2&set=1", wait_until="networkidle")
            pieces = page.locator("#board svg.cm-chessboard .pieces use, #board svg.cm-chessboard [data-piece]")
            pieces.first.wait_for(state="visible", timeout=10000)
            assert pieces.count() >= 2

            puzzle_info = page.evaluate("""async () => {
              const pack = await fetch('/tactics/data/packs/p3_2.json').then(r => r.json());
              const p = pack.entries.find(e => e.set_index === 1 && e.set_position === 1)
                || pack.entries.filter(e => e.set_index === 1)[0];
              return { id: p.id, start_fen: p.start_fen, moves: p.moves.slice(1) };
            }""")
            puzzle_id = puzzle_info["id"]
            moves = puzzle_info["moves"]

            # Make a legal non-mating wrong move first.
            board = chess.Board(puzzle_info["start_fen"])
            wrong_uci = None
            for mv in board.legal_moves:
                if mv.uci() == moves[0]:
                    continue
                board.push(mv)
                is_mate = board.is_checkmate()
                board.pop()
                if not is_mate:
                    wrong_uci = mv.uci()
                    break
            assert wrong_uci is not None

            click_2d_move(page, wrong_uci)
            page.locator("#feedback").filter(has_text="Not the best move").wait_for(timeout=5000)
            assert page.locator("#next-btn").is_hidden()

            # Play the full solution line including opponent replies.
            for ply in range(0, len(moves), 2):
                click_2d_move(page, moves[ply])
                if ply + 2 < len(moves):
                    page.locator("#feedback").filter(has_text="Your move.").wait_for(timeout=5000)
                    page.wait_for_timeout(180)

            page.locator("#next-btn").wait_for(state="visible", timeout=10000)
            page.wait_for_timeout(300)

            # Verify progress persisted across a full reload in IndexedDB.
            page.reload(wait_until="networkidle")
            saved = page.evaluate("""async (pid) => {
              const name = 'ctp.training' + (window.CTP?.basePath || '');
              return await new Promise((resolve, reject) => {
                const req = indexedDB.open(name);
                req.onerror = () => reject(req.error);
                req.onsuccess = () => {
                  const db = req.result;
                  const tx = db.transaction('puzzle_state', 'readonly');
                  const get = tx.objectStore('puzzle_state').get(pid);
                  get.onsuccess = () => { db.close(); resolve(get.result || null); };
                  get.onerror = () => { db.close(); reject(get.error); };
                };
              });
            }""", puzzle_id)
            assert saved is not None, "Completed puzzle was not persisted in IndexedDB"
            # Making a wrong move before solving records status='failed' (documented training rule).
            assert saved["status"] == "failed"

            # Verify a clean solve on p2_1 mate_in_1 records status='solved' without store errors.
            page.goto(f"{base}/play/?pack=p2_1&track=mate_in_1", wait_until="networkidle")
            pieces.first.wait_for(state="visible", timeout=10000)
            m1 = page.evaluate("""async () => {
              const pack = await fetch('/tactics/data/packs/p2_1.json').then(r => r.json());
              const p = pack.entries
                .filter(e => e.track === 'mate_in_1')
                .sort((a, b) => a.track_index - b.track_index)[0];
              return { id: p.id, move: p.moves[1] };
            }""")
            click_2d_move(page, m1["move"])
            page.locator("#next-btn").wait_for(state="visible", timeout=10000)
            page.wait_for_timeout(300)
            m1_saved = page.evaluate("""async (pid) => {
              const name = 'ctp.training' + (window.CTP?.basePath || '');
              return await new Promise((resolve, reject) => {
                const req = indexedDB.open(name);
                req.onerror = () => reject(req.error);
                req.onsuccess = () => {
                  const db = req.result;
                  const tx = db.transaction('puzzle_state', 'readonly');
                  const get = tx.objectStore('puzzle_state').get(pid);
                  get.onsuccess = () => { db.close(); resolve(get.result || null); };
                  get.onerror = () => { db.close(); reject(get.error); };
                };
              });
            }""", m1["id"])
            assert m1_saved is not None and m1_saved["status"] == "solved"

            # Verify Next button advances cleanly and hint/solution work without undefined store errors.
            page.locator("#next-btn").click()
            page.locator("#board svg.cm-chessboard .pieces use").first.wait_for(state="visible")
            page.locator("#hint-btn").click()
            page.locator("#solution-btn").click()
            page.locator("#next-btn").wait_for(state="visible", timeout=10000)

            browser.close()
        assert not errors, f"Static 2D solve errors: {errors}"


def test_3d_board_loads_assets_and_accepts_move(runtime):
    base, mode = runtime
    pw_api = pytest.importorskip("playwright.sync_api")
    with pw_api.sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True, args=WEBGL_ARGS)
        context = browser.new_context(viewport={"width": 1280, "height": 900})
        page = context.new_page()
        page.set_default_timeout(15000)
        errors = track_errors(page)

        page.goto(_url(base, mode, "/settings"), wait_until="networkidle")
        for pieces3d, board3dTheme in [
            ("staunton", "wood"),
            ("walnut", "green"),
            ("deco", "wood"),
        ]:
            seed_settings(page, pieces3d=pieces3d, board3dTheme=board3dTheme)
            page.goto(_url(base, mode, "/play", "?pack=p2_1&track=mate_in_1"), wait_until="networkidle")
            page.wait_for_selector(".board3d-loading.hidden", state="attached", timeout=30000)
            assert page.locator(".board3d-canvas").count() == 1
            mesh_count = page.evaluate("() => window.__ctpBoard.instance.pieceNodes.size")
            assert mesh_count >= 2, f"Expected 3D piece meshes for {pieces3d}, got {mesh_count}"

        # Actually click origin and destination on the 3D WebGL canvas to solve the Mate in 1.
        page.goto(_url(base, mode, "/play", "?pack=p2_1&track=mate_in_1"), wait_until="networkidle")
        page.wait_for_selector(".board3d-loading.hidden", state="attached", timeout=30000)
        page.locator("#feedback").filter(has_text="Your move.").wait_for(timeout=10000)
        # Let any orientation camera transition settle before projecting click coordinates.
        page.wait_for_timeout(500)

        move_uci = page.evaluate("""async () => {
          const isStatic = Boolean(window.CTP?.staticMode);
          if (isStatic) {
            const pack = await fetch('/tactics/data/packs/p2_1.json').then(r => r.json());
            const p = pack.entries.find(e => e.track === 'mate_in_1' && e.track_index === 0)
              || pack.entries.filter(e => e.track === 'mate_in_1').sort((a, b) => a.track_index - b.track_index)[0];
            return p.moves[1];
          }
          const pack = await fetch('/api/content/pack/p2_1').then(r => r.json());
          const cols = await fetch('/api/collections').then(r => r.json());
          const col = cols.find(c => c.key === 'p2_1:mate_in_1');
          const mate1 = pack.entries.filter(e => e.track === 'mate_in_1').sort((a, b) => a.track_index - b.track_index);
          const curId = col?.data?.active?.resume_at || mate1[0].id;
          return pack.entries.find(e => e.id === curId).moves[1];
        }""")
        assert move_uci and len(move_uci) >= 4

        coords = page.evaluate("""(uci) => {
          const b = window.__ctpBoard.instance;
          const rect = b.renderer.domElement.getBoundingClientRect();
          b.camera.updateMatrixWorld();
          const project = (sq, y = 0.05) => {
            const f = sq.charCodeAt(0) - 97;
            const r = Number(sq[1]) - 1;
            const x = f - 3.5;
            const z = 3.5 - r;
            const node = b.pieceNodes.get(sq);
            const v = node ? node.group.position.clone() : b.camera.position.clone().set(x, y, z);
            if (node) v.y += 0.35;
            v.project(b.camera);
            return {
              x: rect.left + (v.x * 0.5 + 0.5) * rect.width,
              y: rect.top + (-v.y * 0.5 + 0.5) * rect.height,
            };
          };
          return { from: project(uci.slice(0, 2)), to: project(uci.slice(2, 4)) };
        }""", move_uci)

        page.mouse.click(coords["from"]["x"], coords["from"]["y"])
        page.wait_for_timeout(150)
        page.mouse.click(coords["to"]["x"], coords["to"]["y"])
        if len(move_uci) == 5:
            promo = page.locator(f'#promotion [data-promo="{move_uci[4]}"]')
            if promo.is_visible():
                promo.click()
        page.locator("#next-btn").wait_for(state="visible", timeout=10000)

        # Learning chapter must stay strictly 2D even when board3d=true.
        page.goto(_url(base, mode, "/phase1/mate_in_1"), wait_until="networkidle")
        page.wait_for_timeout(400)
        assert page.locator(".cm-chessboard").count() > 0
        assert page.locator(".board3d-canvas").count() == 0

        browser.close()
    assert not errors, f"{mode} 3D board errors: {errors}"


def test_mobile_viewport_play_and_visualize(runtime):
    base, mode = runtime
    pw_api = pytest.importorskip("playwright.sync_api")
    with pw_api.sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page(viewport={"width": 390, "height": 844})
        page.set_default_timeout(10000)
        errors = track_errors(page)

        for route, query in [
            ("/play", "?pack=p2_1&track=mate_in_1"),
            ("/visualize/play", "?pack=pv_0&track=mate_in_1"),
        ]:
            page.goto(_url(base, mode, route, query), wait_until="networkidle")
            page.locator("#board svg.cm-chessboard").wait_for(state="visible", timeout=10000)
            overflow = page.evaluate(
                "() => document.documentElement.scrollWidth - window.innerWidth"
            )
            assert overflow <= 2, f"Horizontal overflow ({overflow}px) on {route} ({mode})"
            assert page.locator("#board").is_visible()

        browser.close()
    assert not errors, f"{mode} mobile errors: {errors}"


def test_quiet_play_layout_menus_rating_and_single_row_next(live_server):
    pw_api = pytest.importorskip("playwright.sync_api")
    with pw_api.sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page(viewport={"width": 1280, "height": 900})
        page.set_default_timeout(10000)
        errors = track_errors(page)

        # p1_tagged shows rating + motif tag as clean inline text, Prev/Skip inside turn bar, and single toolbar row.
        page.goto(f"{live_server}/play?pack=p1_tagged", wait_until="networkidle")
        page.locator("#board svg.cm-chessboard").wait_for(state="visible")
        assert page.locator("#turn-bar #prev-puzzle-btn").is_visible()
        assert page.locator("#turn-bar #skip-btn").is_visible()
        assert page.locator("#turn-bar #next-btn").is_hidden()
        # The board mounts before the first puzzle's metadata is rendered.
        page.locator("#play-rating").wait_for(state="visible")
        assert page.locator("#play-rating").inner_text().startswith("Rating ")
        assert page.locator("#play-tag").is_visible()
        assert len(page.locator("#play-tag").inner_text().strip()) > 0
        # Inline metadata sits cleanly inside the right panel, and Flip sits beside the timer.
        assert page.locator("#play-panel #play-moves-list").is_visible()
        assert page.locator("#play-panel #flip-btn").is_visible()
        # Turn bar and board align flush on desktop.
        turn_box = page.locator("#turn-bar").bounding_box()
        board_box = page.locator("#board-shell").bounding_box()
        assert abs(turn_box["width"] - board_box["width"]) < 4
        # Hint, Solution, move nav, and Clear arrows share one horizontal row on desktop.
        hint_box = page.locator("#hint-btn").bounding_box()
        sol_box = page.locator("#solution-btn").bounding_box()
        nav_box = page.locator(".board-toolbar .move-nav").bounding_box()
        clear_box = page.locator("#clear-arrows-btn").bounding_box()
        assert abs(hint_box["y"] - sol_box["y"]) < 4
        assert abs(hint_box["y"] - nav_box["y"]) < 6
        assert abs(hint_box["y"] - clear_box["y"]) < 4

        # Verify Set menu vs Settings gear separation, z-index stacking over board, and mutual close.
        page.click("#play-menu-btn")
        assert page.locator("#play-menu").is_visible()
        assert page.locator("#play-settings-menu").is_hidden()
        assert page.locator("#play-menu #deck-badge").inner_text().strip() == "TAGGED CHECK"
        assert page.locator("#play-menu #browse-deck-head-btn").is_visible()
        assert page.locator("#play-menu #deck-jump-input").is_visible()
        assert page.locator("#play-menu #analysis-btn").is_visible()
        menu_on_top = page.evaluate("""() => {
          const m = document.getElementById('play-menu');
          const r = m.getBoundingClientRect();
          const hit = document.elementFromPoint(r.left + r.width / 2, r.top + 16);
          return m.contains(hit);
        }""")
        assert menu_on_top, "#play-menu is obscured behind another element"

        page.click("#play-settings-btn")
        assert page.locator("#play-settings-menu").is_visible()
        assert page.locator("#play-menu").is_hidden()
        assert page.locator("#play-settings-menu #toggle-3d-btn").is_visible()
        assert page.locator("#play-settings-menu #sound-btn").is_visible()
        settings_on_top = page.evaluate("""() => {
          const m = document.getElementById('play-settings-menu');
          const r = m.getBoundingClientRect();
          const hit = document.elementFromPoint(r.left + r.width / 2, r.top + 16);
          return m.contains(hit);
        }""")
        assert settings_on_top, "#play-settings-menu is obscured behind another element"
        page.keyboard.press("Escape")
        assert page.locator("#play-settings-menu").is_hidden()
        assert page.locator("#last-move").is_hidden()

        # Solve/reveal so Next replaces Skip inside #turn-bar.
        page.on("dialog", lambda d: d.accept())
        page.click("#solution-btn")
        page.locator("#next-btn").wait_for(state="visible")
        assert page.locator("#skip-btn").is_hidden()
        assert page.locator("#turn-bar #next-btn").is_visible()

        # Hidden-rating / hidden-tag pack (p1_mixed) must keep both hidden.
        page.goto(f"{live_server}/play?pack=p1_mixed", wait_until="networkidle")
        page.locator("#board svg.cm-chessboard").wait_for(state="visible")
        assert page.locator("#play-rating").is_hidden()
        assert page.locator("#play-tag").is_hidden()

        # Visualize renders atomic .turn-move chunks on a new line below AFTER.
        page.goto(f"{live_server}/visualize/play?pack=pv_1&set=1", wait_until="networkidle")
        page.click("#v-menu-btn")
        page.select_option("#jump", "8")  # 7 plies
        page.keyboard.press("Escape")
        moves = page.locator("#turn-after .turn-move")
        assert moves.count() >= 4
        # Every chunk starts cleanly and never splits move number from SAN.
        for i in range(moves.count()):
            txt = moves.nth(i).inner_text()
            assert not txt.endswith("."), f"Split move number in chunk: {txt!r}"

        browser.close()
    assert not errors, f"Quiet play UI errors: {errors}"
