"""Live-server fixtures: a real uvicorn process on throwaway state."""
from __future__ import annotations

import os
import socket
import subprocess
import sys
import time
from pathlib import Path

import httpx
import pytest

ROOT = Path(__file__).resolve().parents[2]
STARTUP_TIMEOUT_S = 90


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


@pytest.fixture(scope="session")
def live_server(tmp_path_factory):
    """Start the app exactly as ``run.py`` would, but with isolated state."""
    state_dir = tmp_path_factory.mktemp("e2e_state")
    port = _free_port()
    env = {
        **os.environ,
        "CTART_PROGRESS_DB": str(state_dir / "progress.db"),
        "CTART_ADMIN_STATE": str(state_dir / "admin.json"),
        "ENABLE_ADMIN": "true",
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
                    if httpx.get(base_url + "/", timeout=2).status_code == 200:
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
