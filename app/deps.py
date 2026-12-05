"""Shared FastAPI dependencies and error helpers."""
from __future__ import annotations

from contextlib import contextmanager
from typing import Iterator

from fastapi import HTTPException

from . import features
from .content.store import store
from .templating import admin_enabled


def require_admin() -> None:
    """Router-level guard: Admin Mode can be switched off with ENABLE_ADMIN."""
    if not admin_enabled():
        raise HTTPException(status_code=404, detail="Not found")


def require_feature(name: str):
    """Dependency factory: 404 unless the named feature is switched on."""

    def check() -> None:
        if not features.enabled(name):
            raise HTTPException(status_code=404, detail="Not found")

    return check


def puzzle_or_404(puzzle_id: str) -> dict:
    puzzle = store.get(puzzle_id)
    if not puzzle:
        raise HTTPException(404, "unknown puzzle")
    return puzzle


@contextmanager
def rule_errors() -> Iterator[None]:
    """Report puzzle-rule violations (bad ply, illegal stored move) as HTTP 400."""
    try:
        yield
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
