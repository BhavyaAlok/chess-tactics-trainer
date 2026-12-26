"""Browser tests for the opt-in 3D chess board, piece sets, themes, annotations, and My View."""
import json
import pytest

pytestmark = pytest.mark.browser

WEBGL_ARGS = [
    "--use-gl=angle",
    "--use-angle=swiftshader",
    "--enable-unsafe-swiftshader",
    "--ignore-gpu-blocklist",
]


def _seed_settings(page, **overrides):
    data = {
        "uiTheme": "pastel",
        "theme": "green",
        "pieces": "pieces/standard.svg",
        "board3d": True,
        "board3dTheme": "wood",
        "pieces3d": "staunton",
        "animation": 150,
        "coords": True,
        "sound": False,
        "autonext": False,
    }
    data.update(overrides)
    page.evaluate(
        "s => localStorage.setItem('ctp.settings', JSON.stringify(s))",
        data,
    )


def test_default_2d_sticky_3d_and_learning_stays_2d(live_server):
    api = pytest.importorskip("playwright.sync_api")
    with api.sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True, args=WEBGL_ARGS)
        context = browser.new_context(viewport={"width": 1280, "height": 900})
        page = context.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)

        # Fresh browser defaults to 2D on /play.
        page.goto(live_server + "/play?pack=p2_1&track=fork", wait_until="networkidle")
        assert page.locator(".cm-chessboard").count() == 1
        assert page.locator(".board3d-canvas").count() == 0

        # Toggling 3D on /play mounts the 3D board and persists preference.
        page.click("#play-settings-btn")
        page.click("#toggle-3d-btn")
        page.wait_for_selector(".board3d-loading.hidden", state="attached", timeout=25000)
        assert page.locator(".board3d-canvas").count() == 1
        saved = page.evaluate("() => JSON.parse(localStorage.getItem('ctp.settings'))")
        assert saved["board3d"] is True

        # Navigating to /visualize/play automatically opens in 3D.
        page.goto(live_server + "/visualize/play?pack=pv_0&track=mate_in_1", wait_until="networkidle")
        page.wait_for_selector(".board3d-loading.hidden", state="attached", timeout=25000)
        assert page.locator(".board3d-canvas").count() == 1

        # Learning chapters remain strictly 2D even when board3d=true globally.
        page.goto(live_server + "/phase1/fork", wait_until="networkidle")
        page.wait_for_timeout(600)
        assert page.locator(".cm-chessboard").count() > 0
        assert page.locator(".board3d-canvas").count() == 0

        browser.close()
    assert not errors, f"Unexpected browser errors: {errors}"


def test_settings_options_piece_sets_and_themes(live_server):
    api = pytest.importorskip("playwright.sync_api")
    with api.sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True, args=WEBGL_ARGS)
        context = browser.new_context(viewport={"width": 1280, "height": 900})
        page = context.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)

        page.goto(live_server + "/settings", wait_until="networkidle")
        piece_vals = page.eval_on_selector_all("#pieces3d option", "els => els.map(e => e.value)")
        theme_vals = page.eval_on_selector_all("#board3d-theme option", "els => els.map(e => e.value)")
        assert piece_vals == ["staunton", "walnut", "deco"]
        assert theme_vals == ["wood", "green"]

        # Load every piece set & theme combination cleanly.
        for pieces3d, board3dTheme in [
            ("staunton", "wood"),
            ("walnut", "green"),
            ("deco", "green"),
        ]:
            _seed_settings(page, pieces3d=pieces3d, board3dTheme=board3dTheme)
            page.goto(live_server + "/play?pack=p2_1&track=fork", wait_until="networkidle")
            page.wait_for_selector(".board3d-loading.hidden", state="attached", timeout=30000)
            assert page.locator(".board3d-canvas").count() == 1

        browser.close()
    assert not errors, f"Unexpected browser errors: {errors}"


def test_my_view_save_load_orbit_and_annotations(live_server):
    api = pytest.importorskip("playwright.sync_api")
    with api.sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True, args=WEBGL_ARGS)
        context = browser.new_context(viewport={"width": 1280, "height": 900})
        page = context.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)

        page.goto(live_server + "/settings", wait_until="networkidle")
        _seed_settings(page, pieces3d="staunton", board3dTheme="wood")
        page.goto(live_server + "/play?pack=p2_1&track=fork", wait_until="networkidle")
        page.wait_for_selector(".board3d-loading.hidden", state="attached", timeout=25000)

        myview_toggle = page.locator(".board3d-hud button[data-action='myview-toggle']")
        my_view_btn = page.locator(".board3d-hud button[data-cam='custom']")
        save_btn = page.locator(".board3d-hud button[data-action='save-cam']")
        myview_toggle.click()
        assert my_view_btn.is_disabled()
        myview_toggle.click()

        # Left-click drag on empty sky area orbits the camera.
        cam_before = page.evaluate("() => window.__ctpBoard.instance.camera.position.toArray()")
        box = page.locator(".board3d-canvas").bounding_box()
        page.mouse.move(box["x"] + 50, box["y"] + 60)
        page.mouse.down(button="left")
        page.mouse.move(box["x"] + 190, box["y"] + 120, steps=6)
        page.mouse.up(button="left")
        page.wait_for_timeout(400)
        cam_after = page.evaluate("() => window.__ctpBoard.instance.camera.position.toArray()")
        assert cam_before != cam_after, "Dragging empty area should orbit camera"

        # Save custom view via dropdown -> enables Load saved & persists in localStorage.
        myview_toggle.click()
        save_btn.click()
        page.wait_for_timeout(850)
        saved_view = json.loads(page.evaluate("() => localStorage.getItem('ctp.board3d.customView')"))
        assert set(saved_view.keys()) == {"radius", "phi", "relTheta"}

        # Flipping the board MUST preserve saved radius/phi (not reset to default preset!).
        dist_before_flip = page.evaluate("() => window.__ctpBoard.instance.camera.position.length()")
        page.click("#play-settings-btn")
        page.click("#flip-btn")
        page.wait_for_timeout(650)
        dist_after_flip = page.evaluate("() => window.__ctpBoard.instance.camera.position.length()")
        assert abs(dist_before_flip - dist_after_flip) < 0.35, (
            f"Flipping board reset camera distance: {dist_before_flip} -> {dist_after_flip}"
        )

        # Reloading preserves My View and clicking Load saved marks My View active.
        page.click(".board3d-hud button[data-cam='top']")
        page.wait_for_timeout(500)
        page.reload(wait_until="networkidle")
        page.wait_for_selector(".board3d-loading.hidden", state="attached", timeout=25000)
        myview_toggle.click()
        assert not my_view_btn.is_disabled()
        my_view_btn.click()
        page.wait_for_timeout(600)
        assert "active" in (myview_toggle.get_attribute("class") or "")

        # Capture markers use marker-bevel on occupied squares and marker-dot on empty squares.
        capture_check = page.evaluate("""async () => {
          const b = window.__ctpBoard.instance;
          await b.setPosition('8/8/8/3p4/4P3/8/8/8 w - - 0 1', false);
          b.addLegalMovesMarkers([
            { to: 'd5', flags: 'c', captured: 'p' },
            { to: 'e5', flags: 'n' },
          ]);
          return b.legalDots.map(d => ({ sq: d.square, cls: d.type.class }));
        }""")
        assert capture_check == [
            {"sq": "d5", "cls": "marker-bevel"},
            {"sq": "e5", "cls": "marker-dot"},
        ]

        # Annotation APIs (green, red, blue, orange arrows + circle marker) and Clear.
        counts = page.evaluate("""() => {
          const b = window.__ctpBoard.instance;
          b.addArrow({class:'arrow-success'}, 'e2', 'e4');
          b.addArrow({class:'arrow-danger'}, 'd2', 'd4');
          b.addArrow({class:'arrow-info'}, 'g1', 'f3');
          b.addArrow({class:'arrow-warning'}, 'b1', 'c3');
          b._toggleUserMarker('e4', 'success');
          b._toggleUserMarker('d4', 'danger');
          const before = { arrows: b.arrows.length, markers: b.markers.length };
          b._toggleUserMarker('e4', 'success'); // toggle off
          const afterToggle = { arrows: b.arrows.length, markers: b.markers.length };
          b.removeArrows();
          b.removeMarkers();
          return { before, afterToggle, afterClear: { arrows: b.arrows.length, markers: b.markers.length } };
        }""")
        assert counts["before"] == {"arrows": 4, "markers": 2}
        assert counts["afterToggle"] == {"arrows": 4, "markers": 1}
        assert counts["afterClear"] == {"arrows": 0, "markers": 0}

        # Verify 3D board applies setPosition even when previewFen matches fen_after.
        moved = page.evaluate("""async () => {
          const b = window.__ctpBoard;
          await b.setPosition('8/8/8/8/4P3/8/8/8 b - - 0 1', false);
          return b.instance.pieceNodes.has('e4');
        }""")
        assert moved is True

        browser.close()
    assert not errors, f"Unexpected browser errors: {errors}"
