"""The read-only replacement-candidate pool, against a tiny generated database."""
from __future__ import annotations

import sqlite3

import pytest

from app.content import candidates

SCHEMA = """
CREATE TABLE candidates (
    id TEXT PRIMARY KEY, fen TEXT NOT NULL, start_fen TEXT NOT NULL,
    moves TEXT NOT NULL, solver_moves TEXT NOT NULL, rating INTEGER NOT NULL,
    rd INTEGER NOT NULL, popularity INTEGER NOT NULL, plays INTEGER NOT NULL,
    game_url TEXT NOT NULL DEFAULT '', opening_tags TEXT NOT NULL DEFAULT ''
);
CREATE TABLE candidate_themes (
    candidate_id TEXT NOT NULL, theme TEXT NOT NULL,
    PRIMARY KEY (candidate_id, theme)
) WITHOUT ROWID;
CREATE INDEX idx_cand_rating ON candidates(rating);
"""

# id, rating, popularity, solver move count, themes
ROWS = [
    ("c1500", 1500, 90, 1, ["fork"]),
    ("c1490", 1490, 90, 1, ["pin"]),
    ("c1520", 1520, 60, 2, ["fork", "short"]),
    ("c1700", 1700, 99, 1, ["fork"]),
    ("c1510", 1510, 10, 1, ["fork"]),
]


@pytest.fixture()
def pool(tmp_path, monkeypatch):
    path = tmp_path / "candidates.db"
    con = sqlite3.connect(path)
    con.executescript(SCHEMA)
    for cid, rating, pop, solver_count, themes in ROWS:
        moves = " ".join(["e2e4", "e7e5", "g1f3"][: 2 * solver_count - 1])
        solver = " ".join(moves.split()[0::2])
        con.execute(
            "INSERT INTO candidates VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (cid, "fen", "start fen", moves, solver, rating, 50, pop, 100, "", "Open Game"),
        )
        con.executemany(
            "INSERT INTO candidate_themes VALUES (?,?)", [(cid, t) for t in themes]
        )
    con.commit()
    con.close()
    monkeypatch.setattr(candidates, "DB_PATH", path)
    monkeypatch.setattr(candidates, "META_PATH", tmp_path / "meta.json")
    candidates.reload_meta()
    yield path
    candidates.reload_meta()


def test_missing_database_is_handled_gracefully(tmp_path, monkeypatch):
    monkeypatch.setattr(candidates, "DB_PATH", tmp_path / "absent.db")
    assert not candidates.available()
    assert candidates.get("x") is None
    assert candidates.search(rating=1500) == []


def test_get_returns_a_full_entry_with_themes(pool):
    entry = candidates.get("c1520")
    assert entry["themes"] == ["fork", "short"]
    assert entry["moves"] == ["e2e4", "e7e5", "g1f3"]
    assert entry["solver_moves"] == ["e2e4", "g1f3"]
    assert entry["opening_tags"] == ["Open", "Game"]
    assert candidates.get("missing") is None


def test_search_orders_by_distance_from_the_target_rating(pool):
    found = candidates.search(rating=1500, window=100, min_popularity=0)
    assert [c["id"] for c in found] == ["c1500", "c1490", "c1510", "c1520"]


def test_search_respects_window_popularity_and_limit(pool):
    in_window = candidates.search(rating=1500, window=100, min_popularity=0)
    assert "c1700" not in {c["id"] for c in in_window}
    popular = candidates.search(rating=1500, min_popularity=50)
    assert "c1510" not in {c["id"] for c in popular}
    assert len(candidates.search(rating=1500, window=300, min_popularity=0, limit=2)) == 2


def test_search_filters_by_theme_and_exclusions(pool):
    forks = candidates.search(rating=1500, themes=["fork"], min_popularity=0, window=100)
    assert {c["id"] for c in forks} == {"c1500", "c1520", "c1510"}
    left = candidates.search(
        rating=1500, themes=["fork"], min_popularity=0, window=100, exclude_ids={"c1500"}
    )
    assert "c1500" not in {c["id"] for c in left}


def test_search_filters_by_solver_move_count(pool):
    two_move = candidates.search(rating=1500, min_popularity=0, min_solver_moves=2)
    assert [c["id"] for c in two_move] == ["c1520"]
    one_move_only = candidates.search(
        rating=1500, min_popularity=0, window=100, max_solver_moves=1
    )
    assert "c1520" not in {c["id"] for c in one_move_only}


def test_window_is_clamped_to_something_sane(pool):
    assert candidates.search(rating=1500, window=10**9, min_popularity=0)
    assert candidates.search(rating=1500, window=-5, min_popularity=0)


def test_pool_is_opened_read_only(pool):
    con = candidates._connect()
    with pytest.raises(sqlite3.OperationalError):
        con.execute("DELETE FROM candidates")
    con.close()


def test_meta_is_cached_until_reloaded(pool, tmp_path):
    assert candidates.meta() == {}
    (tmp_path / "meta.json").write_text('{"count": 5}', encoding="utf-8")
    assert candidates.meta() == {}
    candidates.reload_meta()
    assert candidates.meta() == {"count": 5}
