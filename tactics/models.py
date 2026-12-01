"""Data models shared by the pipeline and the app."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(slots=True)
class Puzzle:
    id: str
    fen: str
    moves: tuple[str, ...]
    rating: int
    rd: int
    popularity: int
    plays: int
    themes: frozenset[str]
    game_url: str
    opening_tags: tuple[str, ...]
    daily_date: str
    start_fen: str
    solver_moves: tuple[str, ...]
    norm_fen: str
    sac_squares: tuple[str, ...] = ()
    ends_in_stalemate: bool = False
    ends_in_draw: bool = False
    eco: str | None = None

    @property
    def solver_move_count(self) -> int:
        return len(self.solver_moves)


@dataclass(slots=True)
class Selected:
    puzzle: Puzzle
    track: str | None = None
    track_index: int | None = None
    curriculum_index: int | None = None
    ladder_index: int | None = None
    deck_index: int | None = None
    target_rating: float | None = None
    subtheme: str | None = None

    @property
    def rating(self) -> int:
        return self.puzzle.rating


@dataclass(slots=True)
class TrackReport:
    key: str
    label: str
    requested: int
    selected: int
    min_rating: int | None
    max_rating: int | None
    quality: str
    sub_buckets: dict[str, int]
    filled: int
    notes: list[str]
