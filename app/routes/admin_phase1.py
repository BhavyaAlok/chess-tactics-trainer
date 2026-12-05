"""Admin Mode routes for reviewing and editing Phase 1 chapter lessons."""
from __future__ import annotations

import json
import uuid
from pathlib import Path

import chess
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse
from pydantic import BaseModel

from app.content.store import store
from app.deps import require_admin
from app.services import admin_catalog
from app.templating import render
from tactics.chess_utils import parse_move_tokens
from tactics.config import PHASE1_CHAPTERS_DIR

router = APIRouter(dependencies=[Depends(require_admin)])

VALID_ARROW_KINDS = {"success", "info", "warning", "danger", "secondary"}
VALID_MARKER_KINDS = {
    "frame",
    "framePrimary",
    "frameDanger",
    "circle",
    "circlePrimary",
    "circleDanger",
}
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".gif"}


def _phase1_dir(track: str) -> Path:
    if store.phase1_chapter(track) is None:
        raise HTTPException(404, "unknown Phase 1 chapter")
    return PHASE1_CHAPTERS_DIR / track


def _load_or_seed_chapter_json(track: str) -> dict:
    chapter_dir = _phase1_dir(track)
    lesson_path = chapter_dir / "lesson.json"
    if lesson_path.exists():
        return json.loads(lesson_path.read_text(encoding="utf-8"))
    ch = store.phase1_chapter(track)
    return {
        "track": ch["track"],
        "title": ch["title"],
        "tagline": ch["tagline"],
        "basic_theory": ch["basic_theory"],
        "checklist": list(ch.get("checklist", [])),
        "concepts": list(ch.get("concepts", [])),
    }


def _save_chapter_json(track: str, payload: dict) -> None:
    chapter_dir = _phase1_dir(track)
    chapter_dir.mkdir(parents=True, exist_ok=True)
    lesson_path = chapter_dir / "lesson.json"
    lesson_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    store.load()


def _validate_arrows(raw_arrows: list[dict]) -> list[dict]:
    out: list[dict] = []
    for item in raw_arrows or []:
        from_sq = str(item.get("from", "")).strip().lower()
        to_sq = str(item.get("to", "")).strip().lower()
        kind = str(item.get("kind", "success")).strip()
        try:
            chess.parse_square(from_sq)
            chess.parse_square(to_sq)
        except ValueError as exc:
            raise ValueError(f"Invalid arrow square: {from_sq}->{to_sq}") from exc
        out.append({"from": from_sq, "to": to_sq, "kind": kind if kind in VALID_ARROW_KINDS else "success"})
    return out


def _validate_markers(raw_markers: list[dict]) -> list[dict]:
    out: list[dict] = []
    for item in raw_markers or []:
        sq = str(item.get("sq", "")).strip().lower()
        kind = str(item.get("kind", "framePrimary")).strip()
        try:
            chess.parse_square(sq)
        except ValueError as exc:
            raise ValueError(f"Invalid marker square: {sq}") from exc
        out.append({"sq": sq, "kind": kind if kind in VALID_MARKER_KINDS else "framePrimary"})
    return out


@router.get("/admin/phase0", include_in_schema=False)
def legacy_admin_phase0_redirect():
    return RedirectResponse("/admin/phase1", status_code=307)


@router.get("/admin/phase0/{track}", include_in_schema=False)
def legacy_admin_phase0_track_redirect(track: str):
    return RedirectResponse(f"/admin/phase1/{track}", status_code=307)


@router.get("/admin/phase1", response_class=HTMLResponse)
def admin_phase1_home(request: Request):
    rows = []
    for ch in store.phase1_chapters():
        track = ch["track"]
        chapter_dir = PHASE1_CHAPTERS_DIR / track
        images = (
            sorted(
                p.name
                for p in chapter_dir.iterdir()
                if p.is_file() and p.suffix.lower() in IMAGE_EXTS
            )
            if chapter_dir.exists()
            else []
        )
        concepts = ch.get("concepts", [])
        approved = sum(1 for c in concepts if c.get("status") == "approved")
        rows.append(
            {
                "track": track,
                "index": ch["chapter_index"] + 1,
                "title": ch["title"],
                "total_concepts": len(concepts),
                "approved_concepts": approved,
                "image_count": len(images),
                "has_notes": (chapter_dir / "notes.md").exists(),
                "folder": f"data/phase1/chapters/{track}/",
            }
        )
    return render(
        request,
        "admin_phase1.html",
        active="admin",
        chapters=rows,
        total_approved=sum(r["approved_concepts"] for r in rows),
        total_concepts=sum(r["total_concepts"] for r in rows),
    )


@router.get("/admin/phase1/{track}", response_class=HTMLResponse)
def admin_phase1_chapter(request: Request, track: str):
    chapter = store.phase1_chapter(track)
    if not chapter:
        raise HTTPException(404, "unknown Phase 1 chapter")
    chapter_dir = PHASE1_CHAPTERS_DIR / track
    images = (
        sorted(
            p.name
            for p in chapter_dir.iterdir()
            if p.is_file() and p.suffix.lower() in IMAGE_EXTS
        )
        if chapter_dir.exists()
        else []
    )
    notes_path = chapter_dir / "notes.md"
    notes_text = notes_path.read_text(encoding="utf-8") if notes_path.exists() else ""
    chapters = store.phase1_chapters()
    idx = next(i for i, c in enumerate(chapters) if c["track"] == track)
    examples = [
        {
            "id": ex["id"],
            "number": ex["example_index"] + 1,
            "rating": ex["rating"],
            "themes": ex.get("themes", []),
            "swapped": bool(ex.get("swapped_from")),
            "svg": admin_catalog.board_svg(ex["start_fen"], 170, False),
        }
        for ex in chapter.get("examples", [])
    ]
    return render(
        request,
        "admin_phase1_chapter.html",
        active="admin",
        chapter=chapter,
        examples=examples,
        images=images,
        notes_text=notes_text,
        prev_ch=chapters[idx - 1] if idx > 0 else None,
        next_ch=chapters[idx + 1] if idx + 1 < len(chapters) else None,
    )


@router.get("/admin/phase1/{track}/image/{filename}")
def admin_phase1_image(track: str, filename: str):
    chapter_dir = _phase1_dir(track).resolve()
    target = (chapter_dir / filename).resolve()
    if target.parent != chapter_dir or not target.is_file() or target.suffix.lower() not in IMAGE_EXTS:
        raise HTTPException(404, "image not found")
    return FileResponse(target)


class Phase1TheoryIn(BaseModel):
    title: str
    tagline: str
    basic_theory: str
    checklist: list[str] = []


@router.post("/api/admin/phase1/{track}/theory")
def admin_phase1_save_theory(track: str, body: Phase1TheoryIn):
    data = _load_or_seed_chapter_json(track)
    data["title"] = body.title.strip() or data.get("title", track)
    data["tagline"] = body.tagline.strip()
    data["basic_theory"] = body.basic_theory.strip()
    data["checklist"] = [line.strip() for line in body.checklist if line.strip()]
    _save_chapter_json(track, data)
    return {"ok": True, "track": track}


class Phase1ConceptIn(BaseModel):
    id: str = ""
    title: str
    status: str = "draft"
    summary: str = ""
    bullets: list[str] = []
    fen: str
    moves: str | list[str] = ""
    orientation: str = ""
    caption: str = ""
    arrows: list[dict] = []
    markers: list[dict] = []


@router.post("/api/admin/phase1/{track}/concept")
def admin_phase1_save_concept(track: str, body: Phase1ConceptIn):
    fen = " ".join((body.fen or "").split())
    try:
        board = chess.Board(fen)
    except ValueError as exc:
        raise HTTPException(400, "Invalid FEN") from exc
    if not board.is_valid():
        raise HTTPException(400, "Illegal chess position (check kings and pawns)")
    try:
        moves = parse_move_tokens(board, body.moves)
        arrows = _validate_arrows(body.arrows)
        markers = _validate_markers(body.markers)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc

    status = body.status if body.status in ("draft", "approved") else "draft"
    orientation = (
        body.orientation
        if body.orientation in ("w", "b")
        else ("w" if board.turn == chess.WHITE else "b")
    )
    data = _load_or_seed_chapter_json(track)
    concepts = list(data.get("concepts", []))
    cid = body.id.strip() or f"{track}_c_{uuid.uuid4().hex[:6]}"
    entry = {
        "id": cid,
        "title": body.title.strip() or "Untitled concept",
        "status": status,
        "summary": body.summary.strip(),
        "bullets": [b.strip() for b in body.bullets if b.strip()],
        "fen": board.fen(),
        "moves": moves,
        "orientation": orientation,
        "caption": body.caption.strip(),
        "arrows": arrows,
        "markers": markers,
    }
    replaced = False
    for i, existing in enumerate(concepts):
        if existing.get("id") == cid:
            concepts[i] = entry
            replaced = True
            break
    if not replaced:
        concepts.append(entry)
    data["concepts"] = concepts
    _save_chapter_json(track, data)
    return {"ok": True, "concept": entry}


class Phase1ConceptDeleteIn(BaseModel):
    id: str


@router.post("/api/admin/phase1/{track}/concept/delete")
def admin_phase1_delete_concept(track: str, body: Phase1ConceptDeleteIn):
    data = _load_or_seed_chapter_json(track)
    concepts = [c for c in data.get("concepts", []) if c.get("id") != body.id]
    if len(concepts) == len(data.get("concepts", [])):
        raise HTTPException(404, "unknown concept id")
    data["concepts"] = concepts
    _save_chapter_json(track, data)
    return {"ok": True}
