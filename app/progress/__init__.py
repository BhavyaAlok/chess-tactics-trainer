"""Learner progress: SQLite persistence, runs and rating.

Routes and services import this package as a whole (``from app import progress``)
and call the functions re-exported below.
"""
from __future__ import annotations

from .connection import close, init, use_database
from .dashboard import dashboard, phase1_summary
from .portability import export_all, import_all, reset
from .repository import (
    all_states,
    get_state,
    mark_phase1_example,
    mistakes,
    phase1_completed_map,
    record_completion,
    user_rating,
)

__all__ = [
    "all_states", "close", "dashboard", "export_all",
    "get_state", "import_all", "init", "mark_phase1_example", "mistakes",
    "phase1_completed_map", "phase1_summary", "record_completion",
    "reset", "use_database",
    "user_rating",
]  # fmt: skip
