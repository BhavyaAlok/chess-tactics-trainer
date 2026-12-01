"""Shared Jinja2 template configuration and render helper."""
from __future__ import annotations

import os
from pathlib import Path

from fastapi import Request
from fastapi.templating import Jinja2Templates

from tactics.config import PART1_TRACKS

from . import db

APP_DIR = Path(__file__).resolve().parent
ASSET_VERSION = "20261201-9"

templates = Jinja2Templates(directory=str(APP_DIR / "templates"))


def make_url(path: str, base_path: str = "") -> str:
    """Prefix root-relative paths with ``base_path`` (used by GitHub Pages)."""
    if not path.startswith("/"):
        return path
    prefix = base_path.rstrip("/")
    return f"{prefix}{path}" if prefix else path


def admin_enabled() -> bool:
    raw = os.environ.get("ENABLE_ADMIN", "true").strip().lower()
    return raw not in ("0", "false", "no", "off")


def _apply_defaults(context: dict, *, pack_totals: dict[str, int], base_path: str, static_mode: bool, rating: int | None = None) -> dict:
    context.setdefault("rating", db.user_rating() if rating is None else rating)
    context.setdefault("active", "")
    context.setdefault("pack_totals", pack_totals)
    context.setdefault("total_puzzles", sum(pack_totals.values()))
    context.setdefault("track_count", len(PART1_TRACKS))
    context.setdefault("asset_v", ASSET_VERSION)
    context.setdefault("base_path", base_path)
    context.setdefault("static_mode", static_mode)
    context.setdefault("show_admin", (not static_mode) and admin_enabled())
    context.setdefault("url", lambda p: make_url(p, base_path))
    return context


def render(request: Request, name: str, **context):
    """Render a Jinja2 template with global sidebar/layout context defaults."""
    pack_totals = getattr(request.app.state, "pack_totals", {})
    base_path = context.pop("base_path", "")
    static_mode = bool(context.pop("static_mode", False))
    _apply_defaults(
        context,
        pack_totals=pack_totals,
        base_path=base_path,
        static_mode=static_mode,
    )
    context.setdefault("request", request)
    return templates.TemplateResponse(request=request, name=name, context=context)


def render_html(name: str, *, pack_totals: dict[str, int], base_path: str = "", static_mode: bool = True, **context) -> str:
    """Render a Jinja2 template directly to HTML without an HTTP request (for static builds)."""
    _apply_defaults(
        context,
        pack_totals=pack_totals,
        base_path=base_path,
        static_mode=static_mode,
        rating=context.get("rating", 1500),
    )
    return templates.get_template(name).render(context)
