"""Phase 0 (Learn) runtime pages and unrated practice example API."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

from . import db, game
from .data import store
from .templating import render

router = APIRouter()


def _chapter_cards() -> list[dict]:
    completed = db.phase0_completed_map()
    chapters = []
    for ch in store.phase0_chapters():
        done_ids = completed.get(ch["track"], set())
        ex_ratings = [e["rating"] for e in ch.get("examples", [])]
        concepts = ch.get("concepts", [])
        approved_concepts = sum(1 for c in concepts if c.get("status") == "approved")
        chapters.append(
            {
                "track": ch["track"],
                "chapter_index": ch["chapter_index"],
                "title": ch["title"],
                "tagline": ch["tagline"],
                "concept_count": len(concepts),
                "approved_concepts": approved_concepts,
                "all_approved": bool(concepts) and approved_concepts == len(concepts),
                "example_count": len(ch.get("examples", [])),
                "done_count": sum(1 for e in ch.get("examples", []) if e["id"] in done_ids),
                "min_rating": min(ex_ratings) if ex_ratings else 800,
                "max_rating": max(ex_ratings) if ex_ratings else 1900,
            }
        )
    return chapters


@router.get("/phase0", response_class=HTMLResponse)
def phase0_hub(request: Request):
    p0 = db.phase0_summary(request.app.state.phase0_totals)
    chapters = _chapter_cards()
    learn_total = sum(c["example_count"] for c in chapters)
    return render(
        request,
        "phase0.html",
        chapters=chapters,
        learn_completed=p0["learn_completed"],
        learn_total=learn_total,
        tagged=p0["per_pack"].get("p0_tagged", {"total": 0, "solved": 0, "mistakes": 0}),
        mixed=p0["per_pack"].get("p0_mixed", {"total": 0, "solved": 0, "mistakes": 0}),
        tagged_meta=store.meta("p0_tagged") if "p0_tagged" in store.packs else {},
        mixed_meta=store.meta("p0_mixed") if "p0_mixed" in store.packs else {},
        active="phase0",
    )


@router.get("/phase0/chapters", response_class=HTMLResponse)
def phase0_chapters(request: Request):
    return render(
        request,
        "phase0_chapters.html",
        chapters=_chapter_cards(),
        active="phase0",
    )


@router.get("/phase0/{track}", response_class=HTMLResponse)
def phase0_lesson(request: Request, track: str):
    chapter = store.phase0_chapter(track)
    if not chapter:
        raise HTTPException(404, "unknown Phase 0 chapter")
    chapters = store.phase0_chapters()
    idx = next(i for i, c in enumerate(chapters) if c["track"] == track)
    prev_ch = chapters[idx - 1] if idx > 0 else None
    next_ch = chapters[idx + 1] if idx + 1 < len(chapters) else None
    completed_ids = sorted(db.phase0_completed_map().get(track, set()))
    public_examples = [
        {
            "id": ex["id"],
            "track": ex["track"],
            "example_index": ex["example_index"],
            "start_fen": ex["start_fen"],
            "orientation": ex["orientation"],
            "solver_moves_count": len(ex["solver_moves"]),
            "themes": ex["themes"],
            "completed": ex["id"] in completed_ids,
        }
        for ex in chapter.get("examples", [])
    ]
    return render(
        request,
        "phase0_lesson.html",
        chapter=chapter,
        public_examples=public_examples,
        completed_ids=completed_ids,
        prev_ch=prev_ch,
        next_ch=next_ch,
        active="phase0",
    )


class Phase0AttemptIn(BaseModel):
    example_id: str
    uci: str
    ply: int = Field(0, ge=0)


@router.post("/api/phase0/attempt")
def api_phase0_attempt(body: Phase0AttemptIn):
    example = store.phase0_example(body.example_id)
    if not example:
        raise HTTPException(404, "unknown Phase 0 example")
    try:
        result = game.validate_move(example, body.uci, body.ply)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc

    response: dict = {"validation": result, "completed": False}
    if result["correct"] and result["solved"]:
        db.mark_phase0_example(example["track"], example["id"])
        response["completed"] = True
        response["arrows"] = example.get("arrows", [])
        response["markers"] = example.get("markers", [])
        response["explanation"] = example.get("explanation", "")
        response["themes"] = example.get("themes", [])
        response["rating"] = example.get("rating")
    return response


@router.get("/api/phase0/hint")
def api_phase0_hint(example_id: str, ply: int = 0):
    example = store.phase0_example(example_id)
    if not example:
        raise HTTPException(404, "unknown Phase 0 example")
    try:
        h = game.hint(example, ply)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    h["markers"] = example.get("markers", [])
    return h


@router.get("/api/phase0/solution")
def api_phase0_solution(example_id: str, ply: int = 0):
    example = store.phase0_example(example_id)
    if not example:
        raise HTTPException(404, "unknown Phase 0 example")
    try:
        moves = game.solution(example, ply)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    db.mark_phase0_example(example["track"], example["id"])
    return {
        "moves": moves,
        "arrows": example.get("arrows", []),
        "markers": example.get("markers", []),
        "explanation": example.get("explanation", ""),
    }
