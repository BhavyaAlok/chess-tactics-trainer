"""Recording puzzle completions requested by the client."""
from __future__ import annotations

from dataclasses import dataclass

from app import progress
from app.content import admin_state
from app.domain.game import mate_in


@dataclass(frozen=True)
class CompletionStats:
    """What the client measured while the learner worked on a puzzle."""

    elapsed_ms: int = 0
    hints: int = 0
    wrong_moves: int = 0
    changes: list[dict] | None = None
    practice_only: bool = False


def _record(puzzle: dict, *, result: str, first_try: bool, stats: CompletionStats) -> dict:
    return progress.record_completion(
        puzzle_id=puzzle["id"],
        pack=puzzle["pack"],
        track=puzzle.get("track"),
        result=result,
        first_try=first_try,
        elapsed_ms=stats.elapsed_ms,
        changes=stats.changes,
        practice_only=stats.practice_only,
        puzzle_rating=puzzle["rating"],
    )


def record_solve(puzzle: dict, stats: CompletionStats) -> dict:
    """A finished puzzle; clean only when solved with no hints or wrong moves."""
    first_try = stats.wrong_moves == 0 and stats.hints == 0
    record = _record(
        puzzle, result="solved" if first_try else "missed", first_try=first_try, stats=stats
    )
    themes = sorted(puzzle.get("themes") or [])
    return {
        "recorded": record,
        "themes": themes,
        "rating": puzzle["rating"],
        "first_try": first_try,
        "mate_in": mate_in(themes),
        "note_after": admin_state.note_for(puzzle)["after"],
    }


def record_finish(puzzle: dict, result: str, stats: CompletionStats) -> dict:
    """Skip or reveal. A skip with no mistakes leaves no trace."""
    themes = sorted(puzzle.get("themes") or [])
    if result == "skipped":
        if stats.wrong_moves == 0 and stats.hints == 0:
            return {"recorded": None, "themes": themes}
        record = _record(puzzle, result="missed", first_try=False, stats=stats)
        return {"recorded": record, "themes": themes, "rating": puzzle["rating"]}
    record = _record(puzzle, result="revealed", first_try=False, stats=stats)
    return {
        "recorded": record,
        "themes": themes,
        "rating": puzzle["rating"],
        "note_after": admin_state.note_for(puzzle)["after"],
    }
