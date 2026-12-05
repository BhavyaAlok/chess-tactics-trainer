"""What a learner is allowed to see about a puzzle."""
from __future__ import annotations

from . import packs
from .game import mate_in, orientation


def public_puzzle(
    puzzle: dict, *, reveal: bool = False, note: dict[str, str] | None = None
) -> dict:
    """Client-safe view of a puzzle; hides ratings/themes on test packs."""
    pack = puzzle["pack"]
    themes = sorted(puzzle.get("themes") or [])
    show_themes = packs.shows_themes(pack, reveal=reveal)
    note = note or {}
    return {
        "id": puzzle["id"],
        "pack": pack,
        "start_fen": puzzle["start_fen"],
        "orientation": orientation(puzzle["start_fen"]),
        "rating": puzzle["rating"] if packs.shows_rating(pack, reveal=reveal) else None,
        "themes": themes if show_themes else None,
        "track": puzzle.get("track") if show_themes else None,
        "subtheme": puzzle.get("subtheme") if show_themes else None,
        "track_index": puzzle.get("track_index"),
        "curriculum_index": puzzle.get("curriculum_index"),
        "ladder_index": puzzle.get("ladder_index"),
        "deck_index": puzzle.get("deck_index"),
        "set_index": puzzle.get("set_index"),
        "set_position": puzzle.get("set_position"),
        "pre_index": puzzle.get("pre_index"),
        "solver_moves": len(puzzle.get("solver_moves") or []),
        "mate_in": mate_in(themes) if show_themes else None,
        "game_url": (puzzle.get("game_url") or "") if show_themes else "",
        "note_before": note.get("before", ""),
        "note_after": note.get("after", "") if reveal else "",
        "source": "lichess",
    }
