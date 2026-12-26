"""Shared FastAPI dependencies."""
from __future__ import annotations

from fastapi import HTTPException

from . import features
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
