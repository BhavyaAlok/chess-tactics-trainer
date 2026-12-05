"""Tests for ENABLE_ADMIN gating and static GitHub Pages bundle generation."""
from __future__ import annotations

import json
import re
from pathlib import Path

from fastapi.testclient import TestClient

from app.content.store import store
from app.main import app
from scripts.build_static import build_static
from tactics.config import PART1_TRACKS

ROOT = Path(__file__).resolve().parents[2]


def test_enable_admin_false_blocks_admin_routes_and_links(state_dir, monkeypatch):
    monkeypatch.setenv("ENABLE_ADMIN", "false")

    with TestClient(app) as client:
        home = client.get("/")
        assert home.status_code == 200
        assert 'href="/admin"' not in home.text

        lesson = client.get("/phase0/mate_in_1")
        assert lesson.status_code == 200
        assert "/admin/phase0/" not in lesson.text

        assert client.get("/admin").status_code == 404
        assert client.get("/admin/puzzles").status_code == 404
        assert client.get("/admin/phase0").status_code == 404
        assert client.post("/api/admin/pending", json={"puzzle_id": "x"}).status_code == 404


def test_build_static_bundle_excludes_admin_and_prefixes_base_path(tmp_path):
    out_dir = tmp_path / "dist"
    summary = build_static(out_dir, base_path="/chess-tactics-player")

    assert summary["chapters"] == len(PART1_TRACKS)
    assert summary["pages"] == 10 + len(PART1_TRACKS)
    assert (out_dir / ".nojekyll").exists()

    expected_pages = [
        "index.html",
        "phase0/index.html",
        "phase0/chapters/index.html",
        "prealignment/index.html",
        "part1/index.html",
        "play/index.html",
        "review/index.html",
        "stats/index.html",
        "analysis/index.html",
        "settings/index.html",
        *[f"phase0/{t.key}/index.html" for t in PART1_TRACKS],
    ]
    for rel in expected_pages:
        html = (out_dir / rel).read_text(encoding="utf-8")
        assert "/admin" not in html
        assert "/chess-tactics-player/static/css/base.css" in html
        assert "staticMode: true" in html
        assert 'basePath: "/chess-tactics-player"' in html
        assert "static_hydrate.js" in html

    assert not (out_dir / "admin").exists()
    assert not (out_dir / "static/js/admin.js").exists()
    assert not (out_dir / "static/js/admin_phase0.js").exists()
    assert (out_dir / "static/js/backend.js").exists()
    assert (out_dir / "static/js/static_hydrate.js").exists()

    meta = json.loads((out_dir / "data/meta.json").read_text(encoding="utf-8"))
    assert meta["pack_totals"]["p1"] == 1000
    assert meta["pack_totals"]["pre"] == 60
    assert meta["phase0_totals"]["p0_tagged"] == 50
    assert meta["phase0_totals"]["p0_mixed"] == 100

    pre = json.loads((out_dir / "data/packs/pre.json").read_text(encoding="utf-8"))
    assert len(pre["entries"]) == 60
    assert {e["set_index"] for e in pre["entries"]} == set(range(1, 11))
    assert all(e["set_index"] in range(1, 11) for e in pre["entries"])

    p1 = json.loads((out_dir / "data/packs/p1.json").read_text(encoding="utf-8"))
    assert len(p1["entries"]) == 1000

    p0_chapters = json.loads(
        (out_dir / "data/phase0_chapters.json").read_text(encoding="utf-8")
    )
    assert len(p0_chapters) == len(PART1_TRACKS)


def test_public_js_files_use_relative_imports():
    js_dir = ROOT / "app" / "static" / "js"
    for name in ("backend.js", "board_utils.js", "phase0_lesson.js", "play.js", "static_hydrate.js"):
        src = (js_dir / name).read_text(encoding="utf-8")
        assert not re.search(r"""from\s+["']/static/""", src), f"Root-relative import in {name}"


def test_static_bundle_omits_prealignment_when_the_feature_is_off(tmp_path, monkeypatch):
    """The GitHub Pages build is where a disabled feature must not leak."""
    monkeypatch.setenv("CTART_FEATURES", "prealignment=off")
    out_dir = tmp_path / "dist"
    try:
        summary = build_static(out_dir, base_path="/site")
    finally:
        monkeypatch.undo()
        store.load()

    assert summary["pages"] == 9 + len(PART1_TRACKS)
    assert not (out_dir / "prealignment").exists()
    assert not (out_dir / "data/packs/pre.json").exists()
    meta = json.loads((out_dir / "data/meta.json").read_text(encoding="utf-8"))
    assert "pre" not in meta["pack_totals"] and "pre" not in meta["pack_meta"]
    for page in ("index.html", "part1/index.html", "phase0/index.html"):
        html = (out_dir / page).read_text(encoding="utf-8")
        assert "/prealignment" not in html and "Pre-alignment" not in html, page


def test_static_bundle_hides_prealignment_ratings_and_set_summaries(tmp_path):
    out_dir = tmp_path / "dist"
    build_static(out_dir)
    hub = (out_dir / "prealignment/index.html").read_text(encoding="utf-8")
    assert "data-pre-set=\"10\"" in hub, "all ten sets are listed"
    assert not re.search(r"Rated \d", hub)
    backend = (ROOT / "app/static/js/backend.js").read_text(encoding="utf-8")
    assert 'RATING_HIDDEN = new Set(["p3", "p0_mixed", "pre"])' in backend
    assert "min_rating" not in backend.split("clientPreSets")[1].split("export function")[0]
