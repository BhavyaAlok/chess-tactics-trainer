"""Shared helpers for Playwright browser E2E tests."""
from __future__ import annotations

import contextlib
import http.server
import threading
from pathlib import Path

import pytest

from app.content import admin_state
from scripts.build_static import build_static

WEBGL_ARGS = [
    "--use-gl=angle",
    "--use-angle=swiftshader",
    "--enable-unsafe-swiftshader",
    "--ignore-gpu-blocklist",
]


def track_errors(page) -> list[str]:
    """Fail on any uncaught pageerror, console.error, or failed HTTP response."""
    errors: list[str] = []
    page.on("pageerror", lambda exc: errors.append(f"pageerror: {exc}"))
    page.on(
        "console",
        lambda msg: errors.append(f"console.error: {msg.text}")
        if msg.type == "error"
        else None,
    )
    page.on(
        "response",
        lambda resp: errors.append(f"http {resp.status}: {resp.url}")
        if resp.status >= 400 and not resp.url.endswith("/favicon.ico")
        else None,
    )
    return errors


@contextlib.contextmanager
def serve_static(out_root: Path, base_path: str = "/tactics"):
    """Build and serve the static bundle on a free local port under `base_path`."""
    sub = base_path.strip("/")
    target = out_root / sub if sub else out_root
    # Match live_server: private Admin swaps must not affect test decks.
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(admin_state, "PATH", out_root / "admin.json")
        patch.setattr(admin_state, "_state", None)
        build_static(target, base_path=base_path)

    class _QuietHandler(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, directory=str(out_root), **kwargs)

        def log_message(self, format, *args):  # noqa: A002
            pass

    class _Server(http.server.ThreadingHTTPServer):
        request_queue_size = 64
        daemon_threads = True

    with _Server(("127.0.0.1", 0), _QuietHandler) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}{base_path.rstrip('/')}"
        finally:
            server.shutdown()
            thread.join()


def click_2d_move(page, uci: str, *, board="#board", promotion="#promotion") -> None:
    """Click origin and destination on a 2D cm-chessboard (handling promotions)."""
    page.locator(f'{board} [data-square="{uci[:2]}"]').first.click()
    page.locator(f'{board} [data-square="{uci[2:4]}"]').first.click()
    if len(uci) == 5:
        promo = page.locator(f'{promotion} [data-promo="{uci[4]}"]')
        if promo.is_visible():
            promo.click()


def seed_settings(page, **overrides) -> None:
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
    page.evaluate("s => localStorage.setItem('ctp.settings', JSON.stringify(s))", data)
