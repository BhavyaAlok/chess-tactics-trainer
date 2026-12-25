"""Puzzle JSON API: decks, puzzles, attempts, hints and solutions."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from app import progress
from app.content import admin_state
from app.deps import puzzle_or_404, rule_errors
from app.domain import game, packs
from app.domain.public import public_puzzle
from app.services import completion, deck

router = APIRouter(prefix="/api")


@router.get("/trial-pools")
def api_trial_pools():
    return deck.trial_pools()


@router.get("/deck")
def api_deck(
    pack: str | None = None,
    track: str | None = None,
    filter: str = "all",
    mode: str | None = None,
    set_no: int | None = Query(None, alias="set"),
):
    return deck.build_deck(pack=pack, track=track, filter=filter, mode=mode, set_no=set_no)


@router.get("/puzzle/{puzzle_id}")
def api_puzzle(puzzle: dict = Depends(puzzle_or_404)):
    note = admin_state.note_for(puzzle)
    state = progress.get_state(puzzle["id"])
    reveal = state is not None and packs.reveals_when_tried(puzzle["pack"])
    return {
        "puzzle": public_puzzle(puzzle, reveal=reveal, note=note),
        "state": state,
    }


class TrainingIn(BaseModel):
    changes: list[dict] = Field(default_factory=list, max_length=2)
    practice_only: bool = False


class AttemptIn(TrainingIn):
    puzzle_id: str
    uci: str
    ply: int = Field(0, ge=0)
    elapsed_ms: int = Field(0, ge=0)
    hints: int = Field(0, ge=0)
    wrong_moves: int = Field(0, ge=0)


@router.post("/attempt")
def api_attempt(body: AttemptIn):
    puzzle = puzzle_or_404(body.puzzle_id)
    with rule_errors():
        result = game.validate_move(puzzle, body.uci, body.ply)

    response = {"validation": result, "recorded": None}
    if result["correct"] and result["solved"]:
        stats = completion.CompletionStats(
            elapsed_ms=body.elapsed_ms,
            hints=body.hints,
            wrong_moves=body.wrong_moves,
            changes=body.changes, practice_only=body.practice_only,
        )
        response.update(completion.record_solve(puzzle, stats))
    return response


class FinishIn(TrainingIn):
    puzzle_id: str
    result: str = "revealed"
    elapsed_ms: int = Field(0, ge=0)
    hints: int = Field(0, ge=0)
    wrong_moves: int = Field(0, ge=0)
    ply: int = Field(0, ge=0)


@router.post("/finish")
def api_finish(body: FinishIn):
    if body.result not in ("revealed", "skipped"):
        raise HTTPException(400, "result must be revealed or skipped")
    puzzle = puzzle_or_404(body.puzzle_id)
    stats = completion.CompletionStats(
        elapsed_ms=body.elapsed_ms,
        hints=body.hints,
        wrong_moves=body.wrong_moves,
        changes=body.changes, practice_only=body.practice_only,
    )
    return completion.record_finish(puzzle, body.result, stats)


@router.get("/hint")
def api_hint(ply: int = 0, puzzle: dict = Depends(puzzle_or_404)):
    with rule_errors():
        return game.hint(puzzle, ply)


@router.get("/solution")
def api_solution(ply: int = 0, puzzle: dict = Depends(puzzle_or_404)):
    with rule_errors():
        return {"moves": game.solution(puzzle, ply)}


@router.get("/analysis")
def api_analysis(ply: int = 0, puzzle: dict = Depends(puzzle_or_404)):
    with rule_errors():
        return game.analysis_links(puzzle, ply)
