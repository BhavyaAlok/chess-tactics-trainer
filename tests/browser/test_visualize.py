"""Exercise Phase V hub, V.0, V.1, and prototype modes on FastAPI and static subpath."""
import http.server
import re
import threading
from functools import partial

import pytest

from scripts.build_static import build_static

pytestmark = pytest.mark.browser


@pytest.fixture(params=["static", "local"])
def visualize_base(request, tmp_path, monkeypatch, live_server):
    if request.param == "local":
        yield live_server, "local"
        return
    monkeypatch.setenv("CTART_FEATURES", "visualize")
    build_static(tmp_path / "trainer", base_path="/trainer")
    handler = partial(http.server.SimpleHTTPRequestHandler, directory=str(tmp_path))
    with http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}/trainer", "static"
        finally:
            server.shutdown()
            thread.join()


def test_visualize_modes(live_server):
    # Prototype stays in dev (local FastAPI) only — never shipped in static/main builds.
    base, mode_name = live_server, "local"
    api = pytest.importorskip("playwright.sync_api")
    with api.sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page()
        page.set_default_timeout(5000)
        errors, writes = [], []
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        page.on("request", lambda req: writes.append(req.url) if req.method != "GET" else None)

        play_path = "/visualize/play/" if mode_name == "static" else "/visualize/play"
        page.goto(base + play_path + "?pack=proto")
        pieces = page.locator("#board .pieces use")
        api.expect(pieces).to_have_count(29)
        read_progress = """async () => {
            const ls = localStorage.getItem('ctp.progress.v1');
            const name = 'ctp.training' + (window.CTP?.basePath || '');
            const dbs = await indexedDB.databases();
            if (!dbs.some(d => d.name === name)) return { ls, idb: null };
            return await new Promise((resolve, reject) => {
                const req = indexedDB.open(name);
                req.onerror = () => reject(req.error);
                req.onsuccess = () => {
                    const db = req.result;
                    const stores = [...db.objectStoreNames];
                    if (!stores.length) { db.close(); return resolve({ ls, idb: {} }); }
                    const tx = db.transaction(stores, 'readonly');
                    const out = {};
                    for (const s of stores) {
                        tx.objectStore(s).getAll().onsuccess = e => { out[s] = e.target.result; };
                    }
                    tx.oncomplete = () => { db.close(); resolve({ ls, idb: out }); };
                    tx.onerror = () => { db.close(); reject(tx.error); };
                };
            });
        }"""
        saved = page.evaluate(read_progress)

        # The same session runs with just the three exercise fields and no page UI.
        completed = page.evaluate(r"""async () => {
            const { VisualizeSession } = await import(new URL(
                '../../static/js/visualize/session.js', location.href.split('?')[0].replace(/\/?$/, '/')
            ));
            let count = 0;
            for (const { fen, moves, solution } of JSON.parse(document.querySelector('#examples').textContent)) {
                for (const mode of ['blind', 'frozen']) {
                    for (let depth = 2; depth <= 6; depth++) {
                        const session = new VisualizeSession({ fen, moves, solution }, { mode, depth });
                        const initial = session.displayFen;
                        session.start();
                        for (let i = 0; i < solution.length; i += 2) {
                            if (session.displayFen !== (mode === 'blind' ? null : initial)) {
                                throw new Error('Unexpected board change');
                            }
                            const u = solution[i];
                            const result = session.attempt({
                                from: u.slice(0, 2), to: u.slice(2, 4), promotion: u[4]
                            });
                            if (result.status === 'solved') count++;
                        }
                    }
                }
            }
            return count;
        }""")
        assert completed == 650

        def open_vmenu():
            if page.locator("#v-menu").is_hidden():
                page.click("#v-menu-btn")

        def move(uci):
            for sq in [uci[:2], uci[2:4]]:
                page.locator(f'#board [data-square="{sq}"]').first.click()

        open_vmenu()
        page.select_option("#jump", "5")
        page.select_option("#depth", "6")
        api.expect(page.locator("#start")).to_have_count(0)
        for mode in ("frozen", "blind"):
            open_vmenu()
            page.select_option("#mode", mode)
            page.keyboard.press("Escape")
            pieces.first.wait_for()
            if mode == "blind":
                # Clicking the first square hides pieces and starts solving directly.
                page.locator('#board [data-square="a1"]').first.click()
                api.expect(pieces).to_have_count(0)
                page.locator('#board [data-square="a5"]').first.click()
            else:
                pieces.first.wait_for()
                move("a1a5")
            assert page.inner_text("#feedback") == "Try again."
            before = pieces.evaluate_all("xs => xs.map(x => x.outerHTML)")
            move("f5f6")  # f5 is empty six plies earlier.
            assert "Kh8" in page.inner_text("#turn-after")
            api.expect(page.locator("#turn-after .turn-after-lead")).to_be_visible()
            api.expect(page.locator("#turn-after .turn-after-played")).to_contain_text("Kh8")
            api.expect(page.locator("#history-box")).to_be_hidden()
            api.expect(page.locator("#line")).to_be_hidden()
            assert before == pieces.evaluate_all("xs => xs.map(x => x.outerHTML)")
            move("d1d8")
            assert page.inner_text("#feedback") == "Solved!"
            page.click("#last")
            assert "#" in page.inner_text("#position")
            page.click("#first")
            assert "Start" in page.inner_text("#position")

        open_vmenu()
        page.click("#restart")
        page.keyboard.press("Escape")
        page.click("#one")
        assert "5 plies" in page.inner_text("#position")
        page.click("#reveal")
        assert "Position revealed" in page.inner_text("#position")
        page.click("#solution")
        assert "Solution revealed" in page.inner_text("#feedback")
        assert saved == page.evaluate(read_progress)
        assert not writes and not errors
        browser.close()


def test_phase_v_hub_and_play(visualize_base):
    base, mode_name = visualize_base
    api = pytest.importorskip("playwright.sync_api")
    with api.sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page()
        page.set_default_timeout(5000)
        errors = []
        page.on("pageerror", lambda exc: errors.append(str(exc)))

        hub_path = "/visualize/" if mode_name == "static" else "/visualize"
        play_path = "/visualize/play/" if mode_name == "static" else "/visualize/play"

        # Hub shows only the 3 stage links (no inline stage tables/bands).
        page.goto(base + hub_path)
        api.expect(page.locator("[data-vcard='v0']")).to_be_visible()
        api.expect(page.locator("[data-vcard='v1']")).to_be_visible()
        api.expect(page.locator("[data-vcard='v2']")).to_be_visible()
        api.expect(page.locator("[data-vkey]")).to_have_count(0)
        api.expect(page.locator("[data-band]")).to_have_count(0)
        # How-to tutorial stays collapsed by default and lets the user play the 2-ply Mate in 2.
        api.expect(page.locator("#v-howto")).not_to_have_attribute("open", "")
        page.locator("#v-howto summary").click()
        api.expect(page.locator("#v-hub-demo .vdemo-actual svg")).to_be_visible()
        api.expect(page.locator("#v-hub-demo .vdemo-frozen svg")).to_be_visible()
        api.expect(page.locator("#v-hub-demo .vdemo-step")).to_contain_text("Step 1 / 2")
        page.locator('#v-hub-demo .vdemo-frozen [data-square="f5"]').first.click()
        page.locator('#v-hub-demo .vdemo-frozen [data-square="f6"]').first.click()
        api.expect(page.locator("#v-hub-demo .vdemo-step")).to_contain_text("Step 2 / 2", timeout=5000)
        page.locator('#v-hub-demo .vdemo-frozen [data-square="c1"]').first.click()
        api.expect(page.locator("#v-hub-demo .vdemo-caption")).to_contain_text("BEFORE 40. Rd1")
        page.locator('#v-hub-demo .vdemo-frozen [data-square="d1"]').first.click()
        page.locator('#v-hub-demo .vdemo-frozen [data-square="d8"]').first.click()
        api.expect(page.locator("#v-hub-demo .vdemo-step")).to_contain_text("Solved!")
        if mode_name == "static":
            api.expect(page.locator("a[href*='pack=proto']")).to_have_count(0)

        # V.0 is its own subpage with 10 tracks and no hub stage cards.
        page.click("[data-vcard='v0']")
        api.expect(page).to_have_url(re.compile(r"/visualize/0/?$"))
        api.expect(page.locator("[data-vcard]")).to_have_count(0)
        api.expect(page.locator("[data-vkey^='pv_0:']")).to_have_count(10)
        api.expect(page.locator("#visualize-stage a[href$='/visualize'], #visualize-stage a[href$='/visualize/']")).to_be_visible()

        # V.1 is its own subpage with 9 bands and 36 sets.
        page.goto(base + hub_path)
        page.click("[data-vcard='v1']")
        api.expect(page.locator("[data-vcard]")).to_have_count(0)
        api.expect(page.locator("[data-band]")).to_have_count(9)
        api.expect(page.locator("[data-vkey^='pv_1:']")).to_have_count(36)

        # V.2 is its own TBD subpage.
        page.goto(base + hub_path)
        page.click("[data-vcard='v2']")
        api.expect(page.locator("[data-vcard]")).to_have_count(0)
        api.expect(page.locator("#visualize-stage")).to_contain_text("TBD")

        # V.0 starts at depth 1 with lead-in moves shown, tag visible, and no duplicate ply UI.
        page.goto(base + play_path + "?pack=pv_0&track=mate_in_1")
        api.expect(page.locator("#depth-badge")).to_have_count(0)
        api.expect(page.locator("#start")).to_have_count(0)
        api.expect(page.locator("#badge")).to_contain_text("1 PLY")
        api.expect(page.locator("#history-box")).to_be_hidden()
        api.expect(page.locator("#turn")).to_contain_text("AFTER")
        api.expect(page.locator("#turn-after .turn-after-lead")).to_be_visible()
        api.expect(page.locator("#tag-badge")).to_be_visible()
        api.expect(page.locator("#run-state")).to_contain_text("Run 1")
        api.expect(page.locator("#visualize-back-link")).to_contain_text("V.0 Trial")
        # Rating stays unchanged (unrated).
        assert page.inner_text("#sidebar-rating-value").strip() == "1500"

        # Recording a failure/solution in V.0 Mate in 2 must work cleanly in both local and static builds
        # (regression test for missing puzzle_state store in backend.js on static Visualize pages).
        page.goto(base + play_path + "?pack=pv_0&track=mate_in_2")
        page.locator("#solution").click()
        api.expect(page.locator("#feedback")).to_contain_text("Solution revealed")
        page.wait_for_timeout(400)
        api.expect(page.locator("#toast.bad")).to_have_count(0)
        api.expect(page.locator("#run-state")).to_contain_text("1/5")
        assert page.inner_text("#sidebar-rating-value").strip() == "1500"

        # V.1 hides tag until Show tag is clicked, dropdown omits ply suffix, and plies climb 1,1,2,2,3,4,5,6,7.
        page.goto(base + play_path + "?pack=pv_1&set=1")
        api.expect(page.locator("#badge")).to_contain_text("1 PLY")
        api.expect(page.locator("#history-box")).to_be_hidden()
        api.expect(page.locator("#turn-after .turn-after-lead")).to_be_visible()
        api.expect(page.locator("#jump option").first).to_have_text("Puzzle 1")
        api.expect(page.locator("#tag-badge")).to_be_hidden()
        api.expect(page.locator("#show-tag")).to_be_visible()
        api.expect(page.locator("#visualize-back-link")).to_contain_text("V.1 Elementary")
        # Timer stays at 0:00 before clicking, then starts on first board click.
        page.wait_for_timeout(1150)
        assert page.inner_text("#timer").strip() == "0:00"
        page.locator('#board [data-square="e4"]').first.click()
        page.wait_for_timeout(1150)
        assert page.inner_text("#timer").strip() != "0:00"
        page.click("#show-tag")
        api.expect(page.locator("#tag-badge")).to_be_visible()
        page.click("#v-menu-btn")
        page.select_option("#jump", "8")
        api.expect(page.locator("#badge")).to_contain_text("7 PLIES")
        api.expect(page.locator("#history-box")).to_be_hidden()
        api.expect(page.locator("#turn")).to_contain_text("AFTER")
        api.expect(page.locator("#turn-after .turn-after-lead")).to_be_visible()
        page.click("#analysis-btn")
        api.expect(page.locator("#analysis-panel")).to_be_visible()
        api.expect(page.locator("#analysis-lichess-pgn")).to_have_attribute("href", re.compile(r"lichess\.org/analysis/pgn/"))
        assert page.inner_text("#sidebar-rating-value").strip() == "1500"
        assert not errors
        browser.close()
