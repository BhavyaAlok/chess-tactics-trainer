"""Admin Mode: browse every puzzle, swap in similar-rated replacements, and
flag puzzles for later. All edits land in ``data/admin.json``; pack JSON is
never modified.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

from app.content import admin_state, candidates
from app.content.store import store
from app.deps import require_admin
from app.domain import packs
from app.services import admin_catalog
from app.services.custom_puzzles import build_custom_puzzle
from app.templating import render
from tactics.bake_admin import bake_admin_to_packs
from tactics.lichess import normalize_fen

router = APIRouter(dependencies=[Depends(require_admin)])

AUDIT_PAGE_SIZE = 24
AUDIT_API_SIZE = 100
MAX_CANDIDATE_LIMIT = 60


def _render(request: Request, name: str, **context):
    return render(request, name, active="admin", **context)


def _resolved_or_404(puzzle_id: str) -> tuple[str, dict | None, dict]:
    resolved = store.resolve(puzzle_id)
    if resolved is None:
        raise HTTPException(404, "unknown puzzle")
    return resolved


def _puzzle_url(puzzle_id: str) -> str:
    return f"/admin/puzzle/{puzzle_id}"


@router.get("/admin", response_class=HTMLResponse)
def admin_home(request: Request):
    snap = admin_state.snapshot()
    swapped = sum(len(m) for m in snap["swaps"].values())
    notes_count = len(snap["notes"])
    audit = list(reversed(snap["audit"][-AUDIT_PAGE_SIZE:]))
    return _render(
        request,
        "admin.html",
        total=sum(len(store.entries(p)) for p in admin_catalog.ADMIN_PACKS if p in store.packs),
        swapped=swapped,
        notes_count=notes_count,
        pending_count=len(admin_state.pending_ids()),
        candidate_meta=candidates.meta(),
        candidate_available=candidates.available(),
        audit=audit,
        tracks=store.track_labels(),
    )


def _safe_admin_back(raw: str | None) -> str:
    target = (raw or "").strip()
    if target.startswith("/admin") and not target.startswith("//"):
        return target
    return "/admin/puzzles"


def _optional_int(raw: str | None, name: str) -> int | None:
    text = (raw or "").strip()
    if not text:
        return None
    try:
        return int(text)
    except ValueError as exc:
        raise HTTPException(400, f"{name} must be an integer") from exc


@router.get("/admin/puzzles", response_class=HTMLResponse)
def admin_puzzles(
    request: Request,
    pack: str | None = None,
    track: str | None = None,
    status: str = "all",
    q: str = "",
    rating_min: str | None = None,
    rating_max: str | None = None,
    page: int = 1,
    per_page: int = admin_catalog.DEFAULT_PER_PAGE,
):
    pack = packs.normalize_pack((pack or "").strip() or None)
    track = (track or "").strip() or None
    r_min = _optional_int(rating_min, "rating_min")
    r_max = _optional_int(rating_max, "rating_max")
    if pack not in (None, *admin_catalog.ADMIN_PACKS):
        raise HTTPException(404, "unknown pack")
    listing = admin_catalog.list_puzzles(
        pack=pack,
        track=track,
        status=status,
        query=q,
        rating_min=r_min,
        rating_max=r_max,
        page=page,
        per_page=per_page,
    )
    qs_parts = [p for p in (listing["base_query"], f"page={listing['page']}" if listing["page"] > 1 else "") if p]
    current_url = "/admin/puzzles" + (f"?{'&'.join(qs_parts)}" if qs_parts else "")
    return _render(
        request,
        "admin_puzzles.html",
        rows=listing["rows"],
        total=listing["total"],
        page=listing["page"],
        pages=listing["pages"],
        per_page=per_page,
        pack=pack,
        track=listing["track"],
        status=status,
        q=q,
        rating_min=r_min,
        rating_max=r_max,
        base_query=listing["base_query"],
        current_url=current_url,
        tracks=store.track_labels(),
        candidate_available=candidates.available(),
    )


@router.get("/admin/puzzle/{puzzle_id}", response_class=HTMLResponse)
def admin_puzzle(
    request: Request,
    puzzle_id: str,
    window: int = 60,
    theme: str = "",
    pop: int = 50,
    min_moves: int = 1,
    back: str = "",
):
    pack, effective, original = _resolved_or_404(puzzle_id)
    display = effective or original
    slot_id = display.get("slot_id", display["id"])
    steps = admin_catalog.build_steps(display)
    candidate_rows, chosen_themes = admin_catalog.candidate_rows(
        display, window=window, theme=theme, min_popularity=pop, min_moves=min_moves
    )
    return _render(
        request,
        "admin_puzzle.html",
        pack=pack,
        pack_title=packs.PACK_TITLES.get(pack, pack),
        puzzle=display,
        effective=effective,
        original=original,
        swapped_out=effective is None,
        slot_id=slot_id,
        steps=steps,
        step_data=admin_catalog.step_payload(steps),
        candidates=candidate_rows,
        chosen_themes=chosen_themes,
        window=window,
        theme=theme,
        pop=pop,
        min_moves=min_moves,
        back_url=_safe_admin_back(back),
        pending=admin_state.is_pending(slot_id),
        can_restore=slot_id in admin_state.swaps_for(pack),
        note=admin_state.note_for(display),
        candidate_available=candidates.available(),
        candidate_meta=candidates.meta(),
    )


class SwapIn(BaseModel):
    puzzle_id: str
    new_id: str


@router.post("/api/admin/swap")
def admin_swap(body: SwapIn):
    pack, effective, original = _resolved_or_404(body.puzzle_id)
    replacement = admin_state.get_custom(body.new_id) or candidates.get(body.new_id)
    if replacement is None:
        raise HTTPException(404, "unknown replacement puzzle")
    slot_id = original["id"]
    current_id = (effective or {}).get("id") or admin_state.swaps_for(pack).get(slot_id)
    if body.new_id == current_id:
        return {"ok": True, "redirect": _puzzle_url(slot_id)}
    if body.new_id in store.all_ids():
        raise HTTPException(409, "that puzzle is already in the packs")
    if body.new_id == slot_id:
        admin_state.remove_swap(pack, slot_id)
    else:
        admin_state.apply_swap(
            pack,
            slot_id,
            body.new_id,
            old_rating=original["rating"],
            new_rating=replacement["rating"],
        )
    store.load()
    return {"ok": True, "redirect": _puzzle_url(slot_id if body.new_id == slot_id else body.new_id)}


class CustomIn(BaseModel):
    puzzle_id: str
    fen: str
    moves: str
    rating: int | None = None
    themes: str = ""


@router.post("/api/admin/custom")
def admin_custom(body: CustomIn):
    pack, _, original = _resolved_or_404(body.puzzle_id)
    slot_id = original["id"]
    try:
        puzzle = build_custom_puzzle(
            fen_raw=body.fen,
            moves_raw=body.moves,
            rating=body.rating if body.rating is not None else original["rating"],
            themes_raw=body.themes,
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc

    normalised = normalize_fen(puzzle["start_fen"])
    for entry in store.live_entries():
        if entry.get("slot_id", entry["id"]) == slot_id:
            continue
        if normalize_fen(entry["start_fen"]) == normalised:
            raise HTTPException(409, "that position is already in the packs")

    admin_state.put_custom(puzzle)
    admin_state.apply_swap(
        pack,
        slot_id,
        puzzle["id"],
        old_rating=original["rating"],
        new_rating=puzzle["rating"],
    )
    store.load()
    return {"ok": True, "redirect": _puzzle_url(puzzle["id"])}


class RestoreIn(BaseModel):
    puzzle_id: str


@router.post("/api/admin/restore")
def admin_restore(body: RestoreIn):
    pack, _, original = _resolved_or_404(body.puzzle_id)
    removed = admin_state.remove_swap(pack, original["id"])
    store.load()
    return {"ok": True, "removed": removed, "redirect": _puzzle_url(original["id"])}


class PendingIn(BaseModel):
    puzzle_id: str
    pending: bool


@router.post("/api/admin/pending")
def admin_pending(body: PendingIn):
    _, _, original = _resolved_or_404(body.puzzle_id)
    admin_state.set_pending(original["id"], body.pending)
    return {"ok": True, "puzzle_id": original["id"], "pending": body.pending}


class NoteIn(BaseModel):
    puzzle_id: str
    before: str = ""
    after: str = ""


@router.post("/api/admin/note")
def admin_note(body: NoteIn):
    _, effective, original = _resolved_or_404(body.puzzle_id)
    display = effective or original
    saved = admin_state.set_note(display["id"], body.before, body.after)
    return {"ok": True, "puzzle_id": display["id"], "note": saved}


@router.get("/api/admin/candidates")
def admin_candidates(
    puzzle_id: str,
    window: int = 60,
    theme: str = "",
    pop: int = 50,
    min_moves: int = 1,
    limit: int = 20,
):
    _, effective, original = _resolved_or_404(puzzle_id)
    display = effective or original
    items, themes = admin_catalog.search_candidates(
        display,
        window=window,
        theme=theme,
        min_popularity=pop,
        min_moves=min_moves,
        limit=max(1, min(limit, MAX_CANDIDATE_LIMIT)),
    )
    return {
        "puzzle_id": display["id"],
        "rating": display["rating"],
        "themes": themes,
        "count": len(items),
        "items": items,
        "pool": candidates.meta(),
    }


@router.post("/api/admin/publish")
def admin_publish():
    summary = bake_admin_to_packs()
    return {"ok": True, **summary}


@router.get("/api/admin/state")
def admin_state_api():
    return {
        "swaps": admin_state.all_swaps(),
        "pending": sorted(admin_state.pending_ids()),
        "audit": admin_state.snapshot()["audit"][-AUDIT_API_SIZE:],
        "pool": candidates.meta(),
    }
