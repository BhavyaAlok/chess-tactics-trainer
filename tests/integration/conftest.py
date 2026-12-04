"""Fixtures shared by the Admin Mode integration tests.

The replacement-candidate pool is a huge optional build artifact, so tests use
an in-memory fake with the same interface instead of depending on it.
"""
from __future__ import annotations

import copy

import pytest
from fastapi.testclient import TestClient

from app.content import admin_state, candidates
from app.content.store import store
from app.main import app

CANDIDATE_ID = "candTEST01"


def make_candidate() -> dict:
    base = copy.deepcopy(store.originals["p2"][0])
    return {
        "id": CANDIDATE_ID,
        "fen": base["fen"],
        "start_fen": base["start_fen"],
        "moves": list(base["moves"]),
        "solver_moves": list(base["solver_moves"]),
        "rating": base["rating"],
        "rd": base["rd"],
        "popularity": base["popularity"],
        "plays": base["plays"],
        "themes": ["fork", "middlegame"],
        "game_url": base.get("game_url", ""),
        "opening_tags": list(base.get("opening_tags") or []),
    }


@pytest.fixture()
def admin_client(state_dir, loaded_store, monkeypatch):
    """``(client, candidate)`` with a fake one-entry candidate pool installed."""
    candidate = make_candidate()
    monkeypatch.setattr(candidates, "available", lambda: True)
    monkeypatch.setattr(
        candidates,
        "meta",
        lambda: {
            "count": 1,
            "min_rating": candidate["rating"],
            "max_rating": candidate["rating"],
            "themes": len(candidate["themes"]),
            "seed": 1,
        },
    )
    monkeypatch.setattr(candidates, "get", lambda cid: {**candidate, "id": cid})
    monkeypatch.setattr(candidates, "search", lambda **kwargs: [dict(candidate)])

    with TestClient(app) as client:
        yield client, candidate

    admin_state.reset()
    store.load()
