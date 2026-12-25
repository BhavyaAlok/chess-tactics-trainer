"""Exercise Phase V hub, V.0, V.1, and prototype modes on FastAPI and static subpath."""
import http.server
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

        def move(uci):
            for sq in [uci[:2], uci[2:4]]:
                page.locator(f'#board [data-square="{sq}"]').first.click()

        page.select_option("#jump", "5")
        page.select_option("#depth", "6")
        for mode in ("frozen", "blind"):
            page.select_option("#mode", mode)
            pieces.first.wait_for()
            page.click("#start")
            if mode == "blind":
                api.expect(pieces).to_have_count(0)
            else:
                pieces.first.wait_for()
            move("a1a5")
            assert page.inner_text("#feedback") == "Try again."
            before = pieces.evaluate_all("xs => xs.map(x => x.outerHTML)")
            move("f5f6")  # f5 is empty six plies earlier.
            assert "Kh8" in page.inner_text("#played")
            assert before == pieces.evaluate_all("xs => xs.map(x => x.outerHTML)")
            move("d1d8")
            assert page.inner_text("#feedback") == "Solved!"
            page.click("#last")
            assert "#" in page.inner_text("#position")
            page.click("#first")
            assert "Start" in page.inner_text("#position")

        page.click("#restart")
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

        page.goto(base + hub_path)
        api.expect(page.locator("[data-vtab='v0']")).to_be_visible()
        api.expect(page.locator("[data-vtab='v1']")).to_be_visible()
        api.expect(page.locator("[data-vtab='v2']")).to_be_visible()
        api.expect(page.locator("[data-vkey^='pv_0:']")).to_have_count(10)
        api.expect(page.locator("#vtab-v1")).to_be_hidden()
        page.click("[data-vtab='v1']")
        api.expect(page.locator("#vtab-v1")).to_be_visible()
        api.expect(page.locator("[data-band]")).to_have_count(9)
        api.expect(page.locator("[data-vkey^='pv_1:']")).to_have_count(36)
        if mode_name == "static":
            api.expect(page.locator("a[href*='pack=proto']")).to_have_count(0)

        # V.0 starts at depth 0 on the live board with the tag visible.
        page.goto(base + play_path + "?pack=pv_0&track=mate_in_1")
        api.expect(page.locator("#depth-badge")).to_contain_text("0 plies")
        api.expect(page.locator("#tag-badge")).to_be_visible()
        api.expect(page.locator("#start")).to_be_hidden()
        api.expect(page.locator("#run-state")).to_contain_text("Run 1")
        # Rating stays unchanged (unrated).
        assert page.inner_text("#sidebar-rating-value").strip() == "1500"

        # V.1 hides tag until Show tag is clicked, and puzzle 9 uses 8 plies.
        page.goto(base + play_path + "?pack=pv_1&set=1")
        api.expect(page.locator("#depth-badge")).to_contain_text("0 plies")
        api.expect(page.locator("#tag-badge")).to_be_hidden()
        api.expect(page.locator("#show-tag")).to_be_visible()
        page.click("#show-tag")
        api.expect(page.locator("#tag-badge")).to_be_visible()
        page.select_option("#jump", "8")
        api.expect(page.locator("#depth-badge")).to_contain_text("8 plies")
        api.expect(page.locator("#start")).to_be_visible()
        assert page.inner_text("#sidebar-rating-value").strip() == "1500"
        assert not errors
        browser.close()
