"""Phase 0 admin editing against a temporary copy of the chapter folder."""
from __future__ import annotations

import json
import shutil

import pytest
from fastapi.testclient import TestClient

from app.content import store as store_module
from app.content.store import store
from app.main import app
from app.routes import admin_phase0 as routes
from tactics.config import PHASE0_CHAPTERS_DIR

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 16
CONCEPT = {
    "title": "Fork",
    "fen": "r3k3/8/8/1N6/8/8/8/4K3 w - - 0 1",
    "moves": "Nc7+",
}


@pytest.fixture()
def chapters(state_dir, monkeypatch):
    """Client over a temp chapters dir seeded with one lesson, a note and an image."""
    root = state_dir / "chapters"
    (root / "fork").mkdir(parents=True)
    shutil.copy(PHASE0_CHAPTERS_DIR / "fork" / "lesson.json", root / "fork" / "lesson.json")
    (root / "fork" / "da1.png").write_bytes(PNG)
    (root / "fork" / "notes.md").write_text("remember", encoding="utf-8")
    monkeypatch.setattr(store_module, "PHASE0_CHAPTERS_DIR", root)
    monkeypatch.setattr(routes, "PHASE0_CHAPTERS_DIR", root)
    with TestClient(app) as client:
        yield client, root
    monkeypatch.undo()
    store.load()


def _lesson(root):
    return json.loads((root / "fork" / "lesson.json").read_text(encoding="utf-8"))


def test_overview_and_chapter_pages(chapters):
    client, _ = chapters
    assert client.get("/admin/phase0").status_code == 200
    page = client.get("/admin/phase0/fork")
    assert page.status_code == 200 and "remember" in page.text
    assert client.get("/admin/phase0/not-a-chapter").status_code == 404


def test_theory_is_saved_cleaned_and_shown_to_learners(chapters):
    client, root = chapters
    saved = client.post(
        "/api/admin/phase0/fork/theory",
        json={
            "title": " Forks! ",
            "tagline": " double attack ",
            "basic_theory": " One piece, two targets. ",
            "checklist": [" look for knights ", "", "  ", "count defenders"],
        },
    )
    assert saved.status_code == 200
    data = _lesson(root)
    assert data["title"] == "Forks!" and data["tagline"] == "double attack"
    assert data["checklist"] == ["look for knights", "count defenders"]
    assert "Forks!" in client.get("/phase0/fork").text


def test_blank_title_keeps_the_existing_one(chapters):
    client, root = chapters
    before = store.phase0_chapter("fork")["title"]
    client.post(
        "/api/admin/phase0/fork/theory",
        json={"title": "  ", "tagline": "", "basic_theory": ""},
    )
    assert _lesson(root)["title"] == before


def test_unknown_chapter_edits_are_404(chapters):
    client, _ = chapters
    response = client.post(
        "/api/admin/phase0/nope/theory", json={"title": "x", "tagline": "", "basic_theory": ""}
    )
    assert response.status_code == 404


def test_images_are_served_but_only_from_the_chapter_folder(chapters):
    client, _ = chapters
    ok = client.get("/admin/phase0/fork/image/da1.png")
    assert ok.status_code == 200 and ok.headers["content-type"] == "image/png"
    assert ok.content == PNG
    blocked = (
        "lesson.json", "notes.md", "missing.png", "..%2Flesson.json", "..%5Cfork%5Clesson.json",
    )  # fmt: skip
    for name in blocked:
        assert client.get(f"/admin/phase0/fork/image/{name}").status_code == 404, name
    assert client.get("/admin/phase0/nope/image/da1.png").status_code == 404


def test_concepts_can_be_added_updated_and_deleted(chapters):
    client, root = chapters
    created = client.post("/api/admin/phase0/fork/concept", json=CONCEPT).json()["concept"]
    assert created["status"] == "draft" and created["orientation"] == "w"
    assert created["moves"] == ["b5c7"]
    count = len(_lesson(root)["concepts"])

    updated = client.post(
        "/api/admin/phase0/fork/concept",
        json={**CONCEPT, "id": created["id"], "title": "Renamed", "status": "approved"},
    ).json()["concept"]
    assert updated["id"] == created["id"] and updated["status"] == "approved"
    assert len(_lesson(root)["concepts"]) == count, "same id replaces rather than appends"

    deleted = client.post("/api/admin/phase0/fork/concept/delete", json={"id": created["id"]})
    assert deleted.status_code == 200
    assert len(_lesson(root)["concepts"]) == count - 1
    again = client.post("/api/admin/phase0/fork/concept/delete", json={"id": created["id"]})
    assert again.status_code == 404


def test_concept_defaults_and_sanitising(chapters):
    client, _ = chapters
    concept = client.post(
        "/api/admin/phase0/fork/concept",
        json={
            **CONCEPT,
            "title": "  ",
            "status": "bogus",
            "orientation": "x",
            "bullets": [" a ", ""],
            "arrows": [{"from": "B5", "to": "c7", "kind": "nonsense"}],
            "markers": [{"sq": "E8", "kind": "nonsense"}],
        },
    ).json()["concept"]
    assert concept["title"] == "Untitled concept" and concept["status"] == "draft"
    assert concept["bullets"] == ["a"]
    assert concept["arrows"] == [{"from": "b5", "to": "c7", "kind": "success"}]
    assert concept["markers"] == [{"sq": "e8", "kind": "framePrimary"}]


@pytest.mark.parametrize(
    "bad",
    [
        {"fen": "garbage"},
        {"fen": "8/8/8/8/8/8/8/8 w - - 0 1"},
        {"moves": "Qh8"},
        {"arrows": [{"from": "z9", "to": "a1"}]},
        {"markers": [{"sq": "i1"}]},
    ],
)
def test_invalid_concepts_are_400_and_not_saved(chapters, bad):
    client, root = chapters
    before = _lesson(root)
    response = client.post("/api/admin/phase0/fork/concept", json={**CONCEPT, **bad})
    assert response.status_code == 400
    assert _lesson(root) == before


def test_arrow_and_marker_validators():
    assert routes._validate_arrows([]) == [] and routes._validate_markers(None) == []
    with pytest.raises(ValueError, match="arrow"):
        routes._validate_arrows([{"from": "a1", "to": "a9"}])
    with pytest.raises(ValueError, match="marker"):
        routes._validate_markers([{"sq": ""}])
