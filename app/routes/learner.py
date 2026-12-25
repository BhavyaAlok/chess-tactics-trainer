"""Learner progress API: sessions, export/import and reset."""
from __future__ import annotations

import json

from fastapi import APIRouter, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from app import progress

router = APIRouter(prefix="/api")


@router.post("/collections")
def update_collections(changes: list[dict]):
    from app.progress.connection import transaction
    from app.progress.repository import apply_changes
    with transaction() as conn:
        apply_changes(conn, changes)
    return {"ok": True}


@router.get("/active-ids")
def active_ids():
    from app.content.store import store
    return sorted(store.effective_ids())


@router.get("/training")
def training(history: bool = False):
    from app.progress.connection import fetch_all, transaction
    from app.progress.portability import collection_rows
    from app.services.deck import training_catalog

    with transaction():
        tables = {name: [dict(r) for r in fetch_all(f"SELECT * FROM {name}")]
                  for name in ("meta", "puzzle_state", "phase0_learn_progress")}
        tables["collections"] = collection_rows()
        if history:
            tables["rating_history"] = [dict(r) for r in fetch_all(
                "SELECT rating FROM rating_history ORDER BY id")]
    catalog = training_catalog(s["puzzle_id"] for s in tables["puzzle_state"])
    return JSONResponse({"catalog": catalog, "tables": tables})


@router.get("/collections")
def collections():
    from app.progress.portability import collection_rows
    return collection_rows()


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
