"""Learner progress API: sessions, export/import and reset."""
from __future__ import annotations

import json

from fastapi import APIRouter, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from app import progress

router = APIRouter(prefix="/api")


class SessionIn(BaseModel):
    pack: str | None = None
    track: str | None = None
    mode: str = "train"
    started_at: str
    total: int = 0
    solved: int = 0
    first_try: int = 0
    assisted: int = 0
    elapsed_ms: int = 0


@router.post("/session")
def api_session(body: SessionIn):
    return {"id": progress.record_session(**body.model_dump())}


@router.get("/export")
def api_export():
    response = JSONResponse(progress.export_all())
    response.headers["Content-Disposition"] = (
        'attachment; filename="chess-tactics-progress.json"'
    )
    return response


@router.post("/import")
async def api_import(request: Request):
    try:
        payload = await request.json()
        counts = await run_in_threadpool(progress.import_all, payload)
    except json.JSONDecodeError as exc:
        raise HTTPException(400, "invalid JSON") from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"imported": counts, "rating": progress.user_rating()}


class ResetIn(BaseModel):
    confirm: str


@router.post("/reset")
def api_reset(body: ResetIn):
    if body.confirm != "RESET":
        raise HTTPException(400, "confirmation required")
    progress.reset()
    return {"ok": True, "rating": progress.user_rating()}
