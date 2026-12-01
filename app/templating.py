"""Shared Jinja2 template configuration and render helper."""
from __future__ import annotations

from pathlib import Path

from fastapi import Request
from fastapi.templating import Jinja2Templates

from tactics.config import PART1_TRACKS

from . import db

APP_DIR = Path(__file__).resolve().parent
ASSET_VERSION = "20261201-8"

templates = Jinja2Templates(directory=str(APP_DIR / "templates"))


def render(request: Request, name: str, **context):
    """Render a Jinja2 template with global sidebar/layout context defaults."""
    pack_totals = getattr(request.app.state, "pack_totals", {})
    context.setdefault("rating", db.user_rating())
    context.setdefault("active", "")
    context.setdefault("pack_totals", pack_totals)
    context.setdefault("total_puzzles", sum(pack_totals.values()))
    context.setdefault("track_count", len(PART1_TRACKS))
    context.setdefault("asset_v", ASSET_VERSION)
    context.setdefault("request", request)
    return templates.TemplateResponse(request=request, name=name, context=context)
