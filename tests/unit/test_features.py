"""Feature switches: defaults, features.toml and the CTART_FEATURES override."""
from __future__ import annotations

import pytest

from app import features


@pytest.fixture()
def no_env(monkeypatch):
    monkeypatch.delenv(features.ENV_VAR, raising=False)
    return monkeypatch


def test_committed_default_hides_prealignment(no_env):
    """The repository ships with Pre-alignment off, so pushing it never exposes it."""
    assert features.FEATURES_FILE.exists()
    assert features.enabled(features.PREALIGNMENT) is False


def test_unknown_features_are_off(no_env):
    assert features.enabled("does-not-exist") is False


def test_file_overrides_defaults(no_env, tmp_path):
    path = tmp_path / "features.toml"
    path.write_text("[features]\nprealignment = true\n", encoding="utf-8")
    no_env.setattr(features, "FEATURES_FILE", path)
    assert features.enabled(features.PREALIGNMENT) is True


def test_missing_file_falls_back_to_defaults(no_env, tmp_path):
    no_env.setattr(features, "FEATURES_FILE", tmp_path / "absent.toml")
    assert features.snapshot() == features.DEFAULTS


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("prealignment", True),
        ("PreAlignment", True),
        ("prealignment=on", True),
        ("prealignment=1", True),
        ("prealignment=off", False),
        ("prealignment=false", False),
        ("prealignment=0", False),
        (" prealignment ; other=off ", True),
        ("", False),
    ],
)
def test_env_var_parsing(no_env, raw, expected):
    no_env.setenv(features.ENV_VAR, raw)
    assert features.enabled(features.PREALIGNMENT) is expected


def test_env_overrides_the_file(no_env, tmp_path):
    path = tmp_path / "features.toml"
    path.write_text("[features]\nprealignment = true\n", encoding="utf-8")
    no_env.setattr(features, "FEATURES_FILE", path)
    no_env.setenv(features.ENV_VAR, "prealignment=off")
    assert features.enabled(features.PREALIGNMENT) is False
