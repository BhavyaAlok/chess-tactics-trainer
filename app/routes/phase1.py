"""Phase 1 (Learning: 1.1–1.3) pages and unrated practice-example API."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from pydantic import BaseModel, Field

from app import progress
from app.content.store import store
from app.deps import rule_errors
from app.domain import game
from app.services import views
from app.templating import render

router = APIRouter()


def _example_or_404(example_id: str) -> dict:
    example = store.phase1_example(example_id)
    if not example:
        raise HTTPException(404, "unknown Phase 1 example")
    return example


def _chapter_cards() -> list[dict]:
    return views.phase1_chapter_cards(progress.phase1_completed_map())


@router.get("/phase0", include_in_schema=False)
def legacy_phase0_redirect():
    return RedirectResponse("/phase1", status_code=307)


@router.get("/phase0/chapters", include_in_schema=False)
def legacy_phase0_chapters_redirect():
    return RedirectResponse("/phase1/chapters", status_code=307)


@router.get("/phase0/{track}", include_in_schema=False)
def legacy_phase0_track_redirect(track: str):
    return RedirectResponse(f"/phase1/{track}", status_code=307)


@router.get("/phase1", response_class=HTMLResponse)
def phase1_hub(request: Request):
    return render(request, "hub.html", active="phase1", hub=views.HUBS["phase1"])


@router.get("/phase1/chapters", response_class=HTMLResponse)
def phase1_chapters(request: Request):
    return render(
        request, "phase1_chapters.html", chapters=_chapter_cards(), active="phase1"
    )


@router.get("/phase1/{track}", response_class=HTMLResponse)
def phase1_lesson(request: Request, track: str):
    chapter = store.phase1_chapter(track)
    if not chapter:
        raise HTTPException(404, "unknown Phase 1 chapter")
    chapters = store.phase1_chapters()
    idx = next(i for i, c in enumerate(chapters) if c["track"] == track)
    completed_set = progress.phase1_completed_map().get(track, set())
    completed_ids = sorted(completed_set)
    public_examples = [
        {
            "id": ex["id"],
            "track": ex["track"],
            "example_index": ex["example_index"],
            "start_fen": ex["start_fen"],
            "orientation": ex["orientation"],
            "solver_moves_count": len(ex["solver_moves"]),
            "themes": ex["themes"],
            "completed": ex["id"] in completed_set,
        }
        for ex in chapter.get("examples", [])
    ]
    return render(
        request,
        "phase1_lesson.html",
        chapter=chapter,
        public_examples=public_examples,
        completed_ids=completed_ids,
        prev_ch=chapters[idx - 1] if idx > 0 else None,
        next_ch=chapters[idx + 1] if idx + 1 < len(chapters) else None,
        active="phase1",
    )


class Phase1AttemptIn(BaseModel):
    example_id: str
    uci: str
    ply: int = Field(0, ge=0)


@router.post("/api/phase1/attempt")
def api_phase1_attempt(body: Phase1AttemptIn):
    example = _example_or_404(body.example_id)
    with rule_errors():
        result = game.validate_move(example, body.uci, body.ply)

    response: dict = {"validation": result, "completed": False}
    if result["correct"] and result["solved"]:
        progress.mark_phase1_example(example["track"], example["id"])
        response.update(
            completed=True,
            arrows=example.get("arrows", []),
            markers=example.get("markers", []),
            explanation=example.get("explanation", ""),
            themes=example.get("themes", []),
            rating=example.get("rating"),
        )
    return response


@router.get("/api/phase1/hint")
def api_phase1_hint(example_id: str, ply: int = 0):
    example = _example_or_404(example_id)
    with rule_errors():
        hint = game.hint(example, ply)
    hint["markers"] = example.get("markers", [])
    return hint


@router.get("/api/phase1/solution")
def api_phase1_solution(example_id: str, ply: int = 0):
    example = _example_or_404(example_id)
    with rule_errors():
        moves = game.solution(example, ply)
    progress.mark_phase1_example(example["track"], example["id"])
    return {
        "moves": moves,
        "arrows": example.get("arrows", []),
        "markers": example.get("markers", []),
        "explanation": example.get("explanation", ""),
    }
