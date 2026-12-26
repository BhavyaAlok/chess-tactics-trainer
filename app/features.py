"""Feature switches: hide whole areas of the app without deleting them.

A disabled feature disappears everywhere at once: its pages and API return 404,
its puzzle pack is not loaded, it is left out of navigation and the home page,
and the static GitHub Pages build does not include it.

Resolution order (later wins): built-in defaults, ``features.toml`` at the
repository root, then the ``CTART_FEATURES`` environment variable, e.g.
``CTART_FEATURES=visualize=off`` or ``CTART_FEATURES=visualize``.
"""
from __future__ import annotations

import os
import tomllib
from pathlib import Path

from tactics.config import ROOT

VISUALIZE = "visualize"

# Every known feature and whether it is on when nothing else says so.
DEFAULTS: dict[str, bool] = {VISUALIZE: False}

FEATURES_FILE: Path = ROOT / "features.toml"
ENV_VAR = "CTART_FEATURES"
_OFF = {"0", "false", "no", "off"}


def parse_bool(value: str | bool | None, *, default: bool = False) -> bool:
    """Parse a human-friendly boolean flag (env vars, query strings)."""
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    return value.strip().lower() not in _OFF


def _from_file() -> dict[str, bool]:
    if not FEATURES_FILE.exists():
        return {}
    data = tomllib.loads(FEATURES_FILE.read_text(encoding="utf-8"))
    table = data.get("features", {})
    return {str(k).lower(): bool(v) for k, v in table.items()}


def _from_env() -> dict[str, bool]:
    out: dict[str, bool] = {}
    for token in os.environ.get(ENV_VAR, "").replace(";", ",").split(","):
        name, has_value, value = token.strip().partition("=")
        if name.strip():
            out[name.strip().lower()] = parse_bool(value, default=True) if has_value else True
    return out


def snapshot() -> dict[str, bool]:
    """Current on/off state of every feature (read fresh: the file is tiny)."""
    return {**DEFAULTS, **_from_file(), **_from_env()}


def enabled(name: str) -> bool:
    return snapshot().get(name, False)
