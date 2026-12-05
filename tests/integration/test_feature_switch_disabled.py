"""With a feature switched off it must be gone everywhere, not just unlinked."""
from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from app import features
from app.content.store import store
from app.main import app
from tactics.config import PREALIGNMENT_PACK_FILE


@pytest.fixture()
def prealignment_off(state_dir, monkeypatch):
    """A client booted with Pre-alignment disabled; the store is restored afterwards."""
    monkeypatch.setenv(features.ENV_VAR, "prealignment=off")
    with TestClient(app) as client:
        yield client
    monkeypatch.undo()
    store.load()


@pytest.fixture(scope="module")
def pre_puzzle_id():
    return json.loads(PREALIGNMENT_PACK_FILE.read_text(encoding="utf-8"))["puzzles"][0]["id"]


def test_pack_is_not_even_loaded(prealignment_off):
    assert "pre" not in store.packs
    assert "pre" not in prealignment_off.app.state.pack_totals


@pytest.mark.parametrize(
    "path",
    [
        "/prealignment",
        "/play?pack=pre",
        "/play?pack=pre&set=1",
        "/api/deck?pack=pre",
        "/api/deck?pack=pre&set=2",
    ],
)
def test_pages_and_api_return_404(prealignment_off, path):
    assert prealignment_off.get(path).status_code == 404


def test_puzzles_cannot_be_reached_by_id(prealignment_off, pre_puzzle_id):
    client = prealignment_off
    assert client.get(f"/api/puzzle/{pre_puzzle_id}").status_code == 404
    attempt = client.post("/api/attempt", json={"puzzle_id": pre_puzzle_id, "uci": "e2e4"})
    assert attempt.status_code == 404


def test_navigation_and_home_card_are_gone(prealignment_off):
    for path in ("/", "/part1", "/settings", "/stats"):
        html = prealignment_off.get(path).text
        assert "/prealignment" not in html and "Pre-alignment" not in html, path


def test_other_areas_are_unaffected(prealignment_off):
    for path in ("/", "/part1", "/phase0", "/play?pack=p2", "/review", "/stats"):
        assert prealignment_off.get(path).status_code == 200, path


def test_enabled_state_shows_everything_again(state_dir):
    with TestClient(app) as client:  # tests/conftest.py enables the feature
        assert client.get("/prealignment").status_code == 200
        home = client.get("/").text
        assert "/prealignment" in home and "Pre-alignment" in home
        assert "pre" in client.app.state.pack_totals
