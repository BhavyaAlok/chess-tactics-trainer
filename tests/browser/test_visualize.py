"""Exercise both board modes in a static subdirectory and on FastAPI."""
import http.server
import threading
from functools import partial

import pytest

from scripts.build_static import build_static

pytestmark = pytest.mark.browser


@pytest.fixture(params=["static", "local"])
def visualize_url(request, tmp_path, monkeypatch, live_server):
    if request.param == "local":
        yield live_server + "/visualize"
        return
    monkeypatch.setenv("CTART_FEATURES", "visualize")
    build_static(tmp_path / "trainer", base_path="/trainer")
    handler = partial(http.server.SimpleHTTPRequestHandler, directory=str(tmp_path))
    with http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}/trainer/visualize/"
        finally:
            server.shutdown()
            thread.join()


def test_visualize_modes(visualize_url):
    api = pytest.importorskip("playwright.sync_api")
    with api.sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page()
        page.set_default_timeout(5000)
        errors, writes = [], []
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        page.on("request", lambda req: writes.append(req.url) if req.method != "GET" else None)
        page.goto(visualize_url)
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
                '../static/js/visualize/session.js', location.href.replace(/\/?$/, '/')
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
