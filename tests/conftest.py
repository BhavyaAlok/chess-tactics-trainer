"""Shared fixtures.

The app keeps its state in module-level singletons (the progress database, the
admin edits, the pack store). Every fixture that boots the app therefore points
those at throwaway files first and restores them afterwards, so no test can
touch ``data/progress.db`` or ``data/admin.json``.
"""
from __future__ import annotations

import os
from contextlib import contextmanager
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

# Pre-alignment is switched off by default (features.toml); the suite exercises
# it, so turn it on before the app is imported. Tests for the "off" state
# override this per test.
os.environ["CTART_FEATURES"] = "prealignment"

from app import progress  # noqa: E402
from app.content import admin_state
from app.content.store import store
from app.main import app
from app.progress import connection


@contextmanager
def isolated_state(directory: Path):
    """Use ``directory`` for progress and admin state, then restore the originals."""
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
    """A test with isolated state but no running app (repository/unit level)."""
    with isolated_state(tmp_path):
        yield tmp_path


@pytest.fixture()
def client(state_dir):
    """A fresh app and empty progress database for each test."""
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture(scope="module")
def shared_client(tmp_path_factory):
    """One app per module for read-mostly tests; state persists across its tests."""
    with isolated_state(tmp_path_factory.mktemp("shared")):
        with TestClient(app) as test_client:
            yield test_client


@pytest.fixture(scope="session")
def loaded_store():
    return store.load()
