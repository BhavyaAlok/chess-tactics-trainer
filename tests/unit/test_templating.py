"""Template helpers: URL prefixing, admin switch and asset fingerprint."""
from __future__ import annotations

import pytest

from app import templating


@pytest.mark.parametrize(
    ("path", "base", "expected"),
    [
        ("/static/x.js", "", "/static/x.js"),
        ("/static/x.js", "/repo", "/repo/static/x.js"),
        ("/static/x.js", "/repo/", "/repo/static/x.js"),
        ("relative/x.js", "/repo", "relative/x.js"),
        ("https://example.com/a", "/repo", "https://example.com/a"),
    ],
)
def test_make_url(path, base, expected):
    assert templating.make_url(path, base) == expected


@pytest.mark.parametrize(
    ("value", "enabled"),
    [
        (None, True),
        ("true", True),
        ("1", True),
        ("false", False),
        ("FALSE", False),
        ("0", False),
        ("no", False),
        (" off ", False),
    ],
)
def test_admin_enabled(monkeypatch, value, enabled):
    if value is None:
        monkeypatch.delenv("ENABLE_ADMIN", raising=False)
    else:
        monkeypatch.setenv("ENABLE_ADMIN", value)
    assert templating.admin_enabled() is enabled


def test_asset_version_is_a_stable_fingerprint():
    version = templating._asset_version()
    assert version == templating.ASSET_VERSION == templating._asset_version()
    assert len(version) == 10 and int(version, 16) >= 0
