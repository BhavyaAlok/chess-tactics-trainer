"""Small progress predicate shared by Admin catalog views."""
from __future__ import annotations


def is_open_mistake(state: dict) -> bool:
    return state["times_failed"] > 0 and state["recovery_count"] < 2
