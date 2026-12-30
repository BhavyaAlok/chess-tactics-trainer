"""Learner progress API: sessions, export/import and reset."""
from __future__ import annotations

import json

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from app import features, progress
from app.content.store import store
from app.deps import require_feature
from app.domain import packs
from app.progress.connection import fetch_all, transaction
from app.progress.portability import collection_rows
from app.progress.repository import apply_changes, commit_prepared, get_state, user_rating
from app.services import deck, views
from app.services.deck import training_catalog

router = APIRouter(prefix="/api")


@router.post("/collections")
def update_collections(changes: list[dict]):
    with transaction() as conn:
        apply_changes(conn, changes)
    return {"ok": True}


@router.post("/commit")
def commit_changes(payload: dict):
    with transaction() as conn:
        # SQLite otherwise defers the write lock until after the conflict checks.
        conn.execute("BEGIN IMMEDIATE")
        return commit_prepared(conn, payload)


@router.get("/outcome-input")
def outcome_input(puzzle_id: str):
    with transaction():
        return {"state": get_state(puzzle_id), "rating": user_rating()}


@router.get("/content/catalog")
def content_catalog():
    return training_catalog()


@router.get("/content/pack/{pack}")
def content_pack(pack: str):
    norm = packs.normalize_pack(pack)
    if norm not in store.packs:
        raise HTTPException(404, "unknown pack")
    if packs.is_phase_v(norm) and not features.enabled(features.VISUALIZE):
        raise HTTPException(404, "unknown pack")
    return {
        "pack": norm,
        "meta": store.meta(norm),
        "entries": [deck.serialize_pack_entry(p) for p in store.ordered(norm)],
    }


@router.get("/content/phase1")
def content_phase1():
    return deck.phase1_chapters_payload()


@router.get("/content/visualize", dependencies=[Depends(require_feature(features.VISUALIZE))])
def content_visualize():
    return views.visualize_bundle()


@router.get("/content/trial-pools")
def content_trial_pools():
    return deck.trial_pools()


@router.get("/training")
def training(history: bool = False):
    with transaction():
        tables = {
            name: [dict(r) for r in fetch_all(f"SELECT * FROM {name}")]
            for name in ("meta", "puzzle_state", "phase0_learn_progress")
        }
        tables["collections"] = collection_rows()
        if history:
            tables["rating_history"] = [
                dict(r) for r in fetch_all("SELECT rating FROM rating_history ORDER BY id")
            ]
    catalog = training_catalog(s["puzzle_id"] for s in tables["puzzle_state"])
    return JSONResponse({"catalog": catalog, "tables": tables})


@router.get("/collections")
def collections():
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
