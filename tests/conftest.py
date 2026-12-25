"""Shared fixtures with isolated SQLite progress and admin state."""
from __future__ import annotations

import os
import socket
import subprocess
import sys
import time
from contextlib import contextmanager
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

# Pre-alignment is off by default in features.toml; enable it for the core suite
# so both enabled and disabled paths can be checked cleanly.
os.environ.setdefault("CTART_FEATURES", "prealignment")

from app import progress  # noqa: E402
from app.content import admin_state
from app.content.store import store
from app.main import app
from app.progress import connection

ROOT = Path(__file__).resolve().parent.parent
STARTUP_TIMEOUT_S = 90


@contextmanager
def isolated_state(directory: Path):
    """Point progress DB and admin JSON at ``directory``, then restore."""
    original_db, original_admin = connection.DB_PATH, admin_state.PATH
    progress.use_database(directory / "progress.db")
    admin_state.PATH = directory / "admin.json"
    admin_state._state = None
    try:
        yield
    finally:
        progress.close()
        admin_state.reset()
        admin_state.PATH = original_admin
        admin_state._state = None
        progress.use_database(original_db)


@pytest.fixture()
def state_dir(tmp_path):
    with isolated_state(tmp_path):
        yield tmp_path


@pytest.fixture()
def client(state_dir):
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture(scope="session")
def loaded_store():
    return store.load()


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


@pytest.fixture(scope="session")
def live_server(tmp_path_factory):
    """Start the real uvicorn app on a free port with isolated throwaway state."""
    state_dir = tmp_path_factory.mktemp("live_state")
    port = _free_port()
    env = {
        **os.environ,
        "CTART_PROGRESS_DB": str(state_dir / "progress.db"),
        "CTART_ADMIN_STATE": str(state_dir / "admin.json"),
        "ENABLE_ADMIN": "true",
        "CTART_FEATURES": os.environ["CTART_FEATURES"] + ",visualize",
    }
    log_path = state_dir / "server.log"
    with log_path.open("wb") as log:
        proc = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "app.main:app",
                "--host",
                "127.0.0.1",
                "--port",
                str(port),
                "--log-level",
                "warning",
            ],
            cwd=ROOT,
            env=env,
            stdout=log,
            stderr=subprocess.STDOUT,
        )
        base_url = f"http://127.0.0.1:{port}"
        deadline = time.monotonic() + STARTUP_TIMEOUT_S
        try:
            while True:
                if proc.poll() is not None:
                    pytest.fail(
                        "server exited during startup:\n"
                        + log_path.read_text(errors="replace")
                    )
                try:
                    if httpx.get(base_url + "/", timeout=2).raise_for_status():
                        break
                except httpx.TransportError:
                    pass
                if time.monotonic() > deadline:
                    pytest.fail(
                        "server did not become ready:\n"
                        + log_path.read_text(errors="replace")
                    )
                time.sleep(0.25)
            yield base_url
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()


@pytest.fixture(scope="session")
def http(live_server):
    with httpx.Client(base_url=live_server, timeout=30) as client:
        yield client
