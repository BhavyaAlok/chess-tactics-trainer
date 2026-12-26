"""Small offline fixtures for the dataset builders."""
import json
import sqlite3
from contextlib import closing

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from scripts import validate_packs
from tactics.candidate_build import SCHEMA
from tactics.candidate_pool import iter_candidates, open_candidates_ro, reserved_from_packs, track_matches
from tactics.config import HF_SHARDS, STRICT_QUALITY, Track
from tactics.hf_sample import sample_rows


def test_sampling_is_stable_across_shards_and_batches(tmp_path):
    for index, shard in enumerate(HF_SHARDS):
        rows = [
            dict(PuzzleId=str(i), GameId="game", Themes=["fork", "pin"], OpeningTags=None,
                 FEN="", Moves="", Rating=1300, RatingDeviation=80, Popularity=90, NbPlays=100)
            for i in range(index * 4, index * 4 + 4)
        ]
        pq.write_table(pa.Table.from_pylist(rows), tmp_path / shard)

    sample, count = sample_rows(tmp_path, 3, seed=17, batch_size=1)
    assert (sample, count) == sample_rows(tmp_path, 3, seed=17, batch_size=4)
    assert count == 12
    assert [row["PuzzleId"] for row in sample] == ["11", "10", "7"]
    assert sample[0]["GameUrl"] == "https://lichess.org/game"
    assert sample[0]["Themes"] == "fork pin"
    assert sample[0]["OpeningTags"] == ""


def test_reservations_include_lessons_and_ignore_move_clocks(tmp_path):
    pack = tmp_path / "pack.json"
    lesson = tmp_path / "lesson.json"
    missing = tmp_path / "missing.json"
    position = "8/8/8/8/8/8/6k1/K7 w - -"
    pack.write_text(json.dumps({"puzzles": [{"id": "a", "start_fen": position + " 0 1"}]}))
    example = {"id": "b", "start_fen": position + " 2 5"}
    lesson.write_text(json.dumps({"chapters": [{"examples": [example]}]}))
    assert reserved_from_packs([pack, lesson, missing]) == ({"a", "b"}, {position})
    with pytest.raises(FileNotFoundError):
        reserved_from_packs([pack, missing], required=True)


def test_candidate_range_and_read_only_access(tmp_path):
    path = tmp_path / "candidates #1.db"
    with closing(sqlite3.connect(path)) as conn:
        conn.executescript(SCHEMA)
        for rating in (1199, 1200, 2500, 2501):
            conn.execute(
                "INSERT INTO candidates VALUES (?, '', '', 'a b', 'b', ?, 100, 70, 50, '', '')",
                (str(rating), rating),
            )
        conn.execute("INSERT INTO candidate_themes VALUES ('1200', 'fork')")
        conn.commit()
    entries = list(iter_candidates(path, low=1200, high=2500))
    assert [e["rating"] for e in entries] == [1200, 2500]
    assert [e["themes"] for e in entries] == [["fork"], []]
    assert entries[0]["moves"] == ["a", "b"]
    with closing(open_candidates_ro(path)) as conn, pytest.raises(sqlite3.OperationalError, match="readonly"):
        conn.execute("DELETE FROM candidates")


def test_thresholds_and_track_matching():
    assert STRICT_QUALITY.accepts(70, 50, 100)
    assert not STRICT_QUALITY.accepts(70, 50, 101)
    args = ("example", "Example", 1, ("fork", "pin"))
    assert track_matches(Track(*args), {"fork"})
    assert not track_matches(Track(*args, match="all"), {"fork"})


def test_committed_rated_packs_validate():
    assert validate_packs.main() == 0
