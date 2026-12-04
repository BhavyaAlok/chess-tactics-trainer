"""Phase 0 (Learn) pages and the unrated practice-example API."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

from app import progress
from app.content.store import store
from app.deps import rule_errors
from app.domain import game, packs
from app.templating import render

router = APIRouter()

NO_PROGRESS = {"total": 0, "solved": 0, "mistakes": 0}


def _example_or_404(example_id: str) -> dict:
    example = store.phase0_example(example_id)
    if not example:
        raise HTTPException(404, "unknown Phase 0 example")
    return example


def _chapter_cards() -> list[dict]:
    completed = progress.phase0_completed_map()
    cards = []
    for chapter in store.phase0_chapters():
        done_ids = completed.get(chapter["track"], set())
        examples = chapter.get("examples", [])
        ratings = [e["rating"] for e in examples]
        concepts = chapter.get("concepts", [])
        approved = sum(1 for c in concepts if c.get("status") == "approved")
        cards.append(
            {
                "track": chapter["track"],
                "chapter_index": chapter["chapter_index"],
                "title": chapter["title"],
                "tagline": chapter["tagline"],
                "concept_count": len(concepts),
                "approved_concepts": approved,
                "all_approved": bool(concepts) and approved == len(concepts),
                "example_count": len(examples),
                "done_count": sum(1 for e in examples if e["id"] in done_ids),
                "min_rating": min(ratings) if ratings else 800,
                "max_rating": max(ratings) if ratings else 1900,
            }
        )
    return cards


@router.get("/phase0", response_class=HTMLResponse)
def phase0_hub(request: Request):
    summary = progress.phase0_summary(request.app.state.phase0_totals)
    chapters = _chapter_cards()
    per_pack = summary["per_pack"]
    return render(
        request,
        "phase0.html",
        chapters=chapters,
        learn_completed=summary["learn_completed"],
        learn_total=sum(c["example_count"] for c in chapters),
        tagged=per_pack.get(packs.P0_TAGGED, NO_PROGRESS),
        mixed=per_pack.get(packs.P0_MIXED, NO_PROGRESS),
        tagged_meta=store.meta(packs.P0_TAGGED) if packs.P0_TAGGED in store.packs else {},
        mixed_meta=store.meta(packs.P0_MIXED) if packs.P0_MIXED in store.packs else {},
        active="phase0",
    )


@router.get("/phase0/chapters", response_class=HTMLResponse)
def phase0_chapters(request: Request):
    return render(
        request, "phase0_chapters.html", chapters=_chapter_cards(), active="phase0"
    )


@router.get("/phase0/{track}", response_class=HTMLResponse)
def phase0_lesson(request: Request, track: str):
    chapter = store.phase0_chapter(track)
    if not chapter:
        raise HTTPException(404, "unknown Phase 0 chapter")
    chapters = store.phase0_chapters()
    idx = next(i for i, c in enumerate(chapters) if c["track"] == track)
    completed_ids = sorted(progress.phase0_completed_map().get(track, set()))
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
        prev_ch=chapters[idx - 1] if idx > 0 else None,
        next_ch=chapters[idx + 1] if idx + 1 < len(chapters) else None,
        active="phase0",
    )


class Phase0AttemptIn(BaseModel):
    example_id: str
    uci: str
    ply: int = Field(0, ge=0)


@router.post("/api/phase0/attempt")
def api_phase0_attempt(body: Phase0AttemptIn):
    example = _example_or_404(body.example_id)
    with rule_errors():
        result = game.validate_move(example, body.uci, body.ply)

    response: dict = {"validation": result, "completed": False}
    if result["correct"] and result["solved"]:
        progress.mark_phase0_example(example["track"], example["id"])
        response.update(
            completed=True,
            arrows=example.get("arrows", []),
            markers=example.get("markers", []),
            explanation=example.get("explanation", ""),
            themes=example.get("themes", []),
            rating=example.get("rating"),
        )
    return response


@router.get("/api/phase0/hint")
def api_phase0_hint(example_id: str, ply: int = 0):
    example = _example_or_404(example_id)
    with rule_errors():
        hint = game.hint(example, ply)
    hint["markers"] = example.get("markers", [])
    return hint


@router.get("/api/phase0/solution")
def api_phase0_solution(example_id: str, ply: int = 0):
    example = _example_or_404(example_id)
    with rule_errors():
        moves = game.solution(example, ply)
    progress.mark_phase0_example(example["track"], example["id"])
    return {
        "moves": moves,
        "arrows": example.get("arrows", []),
        "markers": example.get("markers", []),
        "explanation": example.get("explanation", ""),
    }
