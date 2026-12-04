"""FastAPI app for the offline chess tactics trainer."""
from __future__ import annotations

import json
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from tactics.analysis import build_report as build_category_analysis
from tactics.config import PART1_TRACKS

from . import admin_state, db, game
from .admin import router as admin_router
from .admin_phase0 import router as admin_phase0_router
from .data import store
from .phase0 import router as phase0_router
from .templating import APP_DIR, ASSET_VERSION, admin_enabled, render, templates

TITLES = {
    "p0_tagged": "Phase 0 · Tagged check",
    "p0_mixed": "Phase 0 · Untagged test",
    "pre": "Pre-alignment",
    "p1": "Part 1 — Categorised tactics",
    "p2": "Part 2 — Mixed ladder",
    "p3": "Part 3 — Practice test",
}


@asynccontextmanager
async def lifespan(app: FastAPI):
    store.load()
    db.init()
    app.state.pack_totals = {
        key: len(store.entries(key))
        for key in ("pre", "p1", "p2", "p3")
        if key in store.packs
    }
    app.state.phase0_totals = {
        key: len(store.packs[key]["puzzles"])
        for key in ("p0_tagged", "p0_mixed")
        if key in store.packs
    }
    app.state.track_meta = {
        t["key"]: t
        for t in store.manifest.get("report", {})
        .get("part1", {})
        .get("tracks", [])
    }
    yield
    db.close()


def _require_admin() -> None:
    if not admin_enabled():
        raise HTTPException(status_code=404, detail="Not found")


app = FastAPI(title="Chess Tactics Player", lifespan=lifespan)


@app.middleware("http")
async def _static_no_cache(request: Request, call_next):
    response = await call_next(request)
    if request.url.path.startswith(("/static/js/", "/static/css/")):
        response.headers.setdefault("Cache-Control", "no-cache")
    return response


app.mount("/static", StaticFiles(directory=str(APP_DIR / "static")), name="static")
app.state.templates = templates
app.state.asset_v = ASSET_VERSION
app.include_router(phase0_router)
app.include_router(admin_router, dependencies=[Depends(_require_admin)])
app.include_router(admin_phase0_router, dependencies=[Depends(_require_admin)])


def _dashboard() -> dict:
    return db.dashboard(app.state.pack_totals)


# ---------------------------------------------------------------- pages


@app.get("/", response_class=HTMLResponse)
def home(request: Request):
    d = _dashboard()
    p0 = db.phase0_summary(app.state.phase0_totals)
    learn_total = sum(len(ch.get("examples", [])) for ch in store.phase0_chapters())
    p0_tagged = p0["per_pack"].get("p0_tagged", {})
    p0_mixed = p0["per_pack"].get("p0_mixed", {})
    p0_done = (
        p0["learn_completed"]
        + p0_tagged.get("solved", 0)
        + p0_mixed.get("solved", 0)
    )
    p0_total = learn_total + p0_tagged.get("total", 0) + p0_mixed.get("total", 0)
    cards = [
        {
            "key": "p0",
            "title": "Thematic Learning",
            "subtitle": f"{len(store.phase0_chapters())} chapters",
            "blurb": "",
            "href": "/phase0",
            "progress": {"solved": p0_done, "total": p0_total},
            "meta": {"actual_lo": 800, "actual_hi": 1900, "count": p0_total},
        },
        {
            "key": "pre",
            "title": "Pre-alignment",
            "subtitle": "10 sets · 60 puzzles",
            "blurb": "",
            "href": "/prealignment",
            "progress": d["per_pack"].get("pre", {}),
            "meta": store.meta("pre") if "pre" in store.packs else {},
        },
        {
            "key": "p1",
            "title": "Thematic Practice",
            "subtitle": f"{len(PART1_TRACKS)} tracks",
            "blurb": "",
            "href": "/part1",
            "progress": d["per_pack"].get("p1", {}),
            "meta": store.meta("p1"),
        },
    ]
    return render(request, "home.html", d=d, cards=cards, active="home")


def _prealignment_sets() -> list[dict]:
    states = db.all_states()
    entries = store.entries("pre") if "pre" in store.packs else []
    limit = store.meta("pre").get("time_limit_seconds", 600) if "pre" in store.packs else 600
    sets = []
    for info in store.pre_sets():
        items = [e for e in entries if e.get("set_index") == info["set_index"]]
        set_states = [states.get(e["id"]) for e in items]
        solved = sum(1 for s in set_states if s and s["solved"])
        mistakes = sum(
            1 for s in set_states if s and s["wrong"] and not s["solved"]
        )
        sets.append(
            {
                **info,
                "number": info["set_index"],
                "solved": solved,
                "attempted": sum(1 for s in set_states if s),
                "mistakes": mistakes,
                "seconds_per_puzzle": limit,
                "total_seconds": limit * info["count"],
            }
        )
    return sets


@app.get("/prealignment", response_class=HTMLResponse)
def prealignment(request: Request):
    d = _dashboard()
    sets = _prealignment_sets()
    total = sum(item["count"] for item in sets)
    merged = {
        "total": total,
        "solved": sum(item["solved"] for item in sets),
        "attempted": sum(item["attempted"] for item in sets),
        "mistakes": sum(item["mistakes"] for item in sets),
    }
    return render(
        request,
        "prealignment.html",
        d=d,
        sets=sets,
        merged=merged,
        next_set=next(
            (item["number"] for item in sets if item["solved"] < item["count"]),
            sets[0]["number"] if sets else 1,
        ),
        meta=store.meta("pre") if "pre" in store.packs else {},
        active="pre",
    )


@app.get("/part1", response_class=HTMLResponse)
def part1(request: Request):
    d = _dashboard()
    labels = {t.key: t for t in PART1_TRACKS}
    tracks = []
    for item in store.track_labels():
        key = item["key"]
        meta = app.state.track_meta.get(key, {})
        progress = d["per_track"].get(key, {})
        tracks.append(
            {
                **item,
                "note": getattr(labels.get(key), "note", ""),
                "min_rating": meta.get("min_rating"),
                "max_rating": meta.get("max_rating"),
                "solved": progress.get("solved", 0),
                "attempted": progress.get("attempted", 0),
                "mistakes": progress.get("mistakes", 0),
            }
        )
    merged = {
        "total": app.state.pack_totals["p1"],
        "solved": d["per_pack"].get("p1", {}).get("solved", 0),
        "attempted": d["per_pack"].get("p1", {}).get("attempted", 0),
        "mistakes": d["per_pack"].get("p1", {}).get("mistakes", 0),
    }
    return render(
        request,
        "part1.html",
        d=d,
        tracks=tracks,
        merged=merged,
        meta=store.meta("p1"),
        active="part1",
    )


@app.get("/play", response_class=HTMLResponse)
def play(
    request: Request,
    pack: str | None = None,
    track: str | None = None,
    mode: str | None = None,
    filter: str = "all",
    start: str | None = None,
    set_no: int | None = Query(None, alias="set"),
):
    if mode in ("mistakes", "due", "solved"):
        title = {
            "mistakes": "Mistake review",
            "due": "Due review",
            "solved": "Solved history",
        }[mode]
        subtitle = {
            "mistakes": "Puzzles you have missed or revealed.",
            "due": "Puzzles scheduled by the spaced-repetition ladder.",
            "solved": "Puzzles you have solved — replay any position anytime.",
        }[mode]
    else:
        if pack not in store.packs:
            raise HTTPException(404, "unknown pack")
        title = TITLES[pack]
        if pack == "pre":
            set_count = store.meta("pre").get("sets", 10)
            if set_no is None:
                set_no = 1
            if not 1 <= set_no <= set_count:
                raise HTTPException(404, "unknown set")
            title = f"Pre-alignment · Set {set_no}"
            subtitle = (
                f"Rated set {set_no} of {set_count} · 6 puzzles · "
                "10:00 per puzzle (up to 1 hour)."
            )
        elif pack == "p1" and track == "all":
            title = "All Part 1"
        elif pack == "p1" and track:
            label = next((t.label for t in PART1_TRACKS if t.key == track), track)
            title = f"Part 1 · {label}"
        if pack != "pre":
            subtitle = {
                "p0_tagged": "Phase 0 tagged readiness check: 50 positions climbing from ~1000 to ~1400 (unrated).",
                "p0_mixed": "Phase 0 untagged test: 100 shuffled positions (~1000–1600), motifs hidden until solved (unrated).",
                "p1": "Solve each position. The track's difficulty climbs as you go.",
                "p2": "Themes stay hidden. Difficulty climbs from 1500 to 2400.",
                "p3": "Practice test: shuffled, first attempt scored, retries allowed.",
            }[pack]
    track_labels = {t.key: t.label for t in PART1_TRACKS}
    track_labels["extra"] = "Extra tactics"
    return render(
        request,
        "play.html",
        title=title,
        subtitle=subtitle,
        pack=pack,
        track=track,
        mode=mode,
        filter=filter,
        start=start or "",
        set_no=set_no or "",
        track_labels=track_labels,
        active=(
            "pre"
            if pack == "pre"
            else "phase0"
            if pack in ("p0_tagged", "p0_mixed")
            else (pack or "review")
        ),
    )


@app.get("/review", response_class=HTMLResponse)
def review(request: Request):
    d = _dashboard()

    def hydrate(states: list[dict]) -> list[dict]:
        out = []
        for state in states:
            p = store.get(state["puzzle_id"])
            if not p:
                continue
            out.append(
                {
                    **state,
                    "rating": p["rating"],
                    "themes": sorted(p.get("themes") or []),
                    "pack": p["pack"],
                    "track": p.get("track"),
                    "track_label": next(
                        (t.label for t in PART1_TRACKS if t.key == p.get("track")),
                        p.get("track"),
                    ),
                }
            )
        return out

    return render(
        request,
        "review.html",
        d=d,
        mistakes=hydrate(db.mistakes(400)),
        solved_rows=hydrate(db.solved_list(400)),
        active="review",
    )


@app.get("/stats", response_class=HTMLResponse)
def stats(request: Request):
    d = _dashboard()
    labels = {t.key: t.label for t in PART1_TRACKS}
    labels["extra"] = "Extra tactics"
    return render(
        request,
        "stats.html",
        d=d,
        labels=labels,
        track_totals={t["key"]: t["count"] for t in store.track_labels()},
        manifest=store.manifest,
        active="stats",
    )


@app.get("/analysis", response_class=HTMLResponse)
def category_analysis(request: Request):
    p1_entries = store.entries("p1")
    all_entries = [
        e for key in ("p1", "p2", "p3") for e in store.entries(key)
    ]
    report = build_category_analysis(p1_entries, all_entries)
    return render(
        request,
        "analysis.html",
        report=report,
        active="stats",
    )


@app.get("/settings", response_class=HTMLResponse)
def settings(request: Request):
    d = _dashboard()
    return render(
        request,
        "settings.html",
        d=d,
        manifest=store.manifest,
        active="settings",
    )


# ---------------------------------------------------------------- API


@app.get("/api/deck")
def api_deck(
    pack: str | None = None,
    track: str | None = None,
    filter: str = "all",
    mode: str | None = None,
    set_no: int | None = Query(None, alias="set"),
):
    states = db.all_states()
    now = db.now_iso()

    if mode in ("mistakes", "due", "solved"):
        if mode == "mistakes":
            source_rows = db.mistakes(2000)
            title = "Mistake review"
        elif mode == "due":
            source_rows = db.due_list(2000)
            title = "Due review"
        else:
            source_rows = db.solved_list(2000)
            title = "Solved history"
        entries = [store.get(r["puzzle_id"]) for r in source_rows]
        entries = [p for p in entries if p]
        pack = None
        meta = {}
    else:
        if pack not in store.packs:
            raise HTTPException(404, "unknown pack")
        if pack == "pre":
            set_count = store.meta("pre").get("sets", 10)
            if set_no is None:
                set_no = 1
            if not 1 <= set_no <= set_count:
                raise HTTPException(404, "unknown set")
            title = f"Pre-alignment · Set {set_no}"
        entries = store.ordered(pack, track, set_no)
        if pack == "p1" and track == "all":
            title = "All Part 1"
        elif pack == "p1" and track:
            if not entries:
                raise HTTPException(404, "unknown track")
            label = next((t.label for t in PART1_TRACKS if t.key == track), track)
            title = f"Part 1 · {label}"
        elif pack != "pre":
            title = TITLES[pack]
        meta = store.meta(pack)

    def status(state: dict | None) -> str:
        if state is None:
            return "new"
        if state["solved"]:
            return "solved"
        if state["wrong"]:
            return "wrong"
        if state["revealed"]:
            return "revealed"
        return "seen"

    def keep(state: dict | None) -> bool:
        if mode in ("mistakes", "due", "solved"):
            return True
        if filter == "all":
            return True
        if filter == "new":
            return state is None
        if filter == "unsolved":
            return not (state and state["solved"])
        if filter == "solved":
            return bool(state and state["solved"])
        if filter == "wrong":
            return bool(state and state["wrong"] and not state["solved"])
        if filter == "revealed":
            return bool(state and state["revealed"] and not state["solved"])
        if filter == "due":
            return bool(state and state["due_at"] and state["due_at"] <= now)
        return True

    items = []
    visible_pack = pack if pack else "mixed"
    for entry in entries:
        state = states.get(entry["id"])
        if not keep(state):
            continue
        items.append(
            {
                "id": entry["id"],
                "index": len(items),
                "rating": (
                    entry["rating"]
                    if visible_pack not in ("p3", "p0_mixed")
                    else None
                ),
                "track": (
                    entry.get("track")
                    if visible_pack in ("p1", "p0_tagged", "pre", "mixed")
                    else None
                ),
                "subtheme": (
                    entry.get("subtheme")
                    if visible_pack in ("p1", "p0_tagged", "pre", "mixed")
                    else None
                ),
                "themes": (
                    sorted(entry.get("themes") or [])
                    if visible_pack in ("p1", "p0_tagged", "pre", "mixed")
                    else None
                ),
                "set_index": entry.get("set_index"),
                "set_position": entry.get("set_position"),
                "state": status(state),
            }
        )

    return {
        "pack": pack,
        "track": track,
        "mode": mode,
        "filter": filter,
        "title": title,
        "count": len(items),
        "total": len(entries),
        "meta": meta,
        "items": items,
    }


@app.get("/api/puzzle/{puzzle_id}")
def api_puzzle(puzzle_id: str):
    puzzle = store.get(puzzle_id)
    if not puzzle:
        raise HTTPException(404, "unknown puzzle")
    state = db.get_state(puzzle_id)
    return {"puzzle": game.public_puzzle(puzzle), "state": state}


class AttemptIn(BaseModel):
    puzzle_id: str
    uci: str
    ply: int = Field(0, ge=0)
    elapsed_ms: int = Field(0, ge=0)
    hints: int = Field(0, ge=0)
    wrong_moves: int = Field(0, ge=0)


@app.post("/api/attempt")
def api_attempt(body: AttemptIn):
    puzzle = store.get(body.puzzle_id)
    if not puzzle:
        raise HTTPException(404, "unknown puzzle")
    try:
        result = game.validate_move(puzzle, body.uci, body.ply)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc

    response = {"validation": result, "recorded": None}
    if result["correct"] and result["solved"]:
        first_try = body.wrong_moves == 0 and body.hints == 0
        record = db.record_completion(
            puzzle_id=puzzle["id"],
            pack=puzzle["pack"],
            track=puzzle.get("track"),
            result="solved" if first_try else "missed",
            first_try=first_try,
            elapsed_ms=body.elapsed_ms,
            hints=body.hints,
            wrong_moves=body.wrong_moves,
            ply=result["next_ply"],
            puzzle_rating=puzzle["rating"],
        )
        response["recorded"] = record
        response["themes"] = sorted(puzzle.get("themes") or [])
        response["rating"] = puzzle["rating"]
        response["first_try"] = first_try
        response["mate_in"] = game.mate_in(puzzle.get("themes") or [])
        response["note_after"] = admin_state.get_note(puzzle["id"])["after"]
    return response


class FinishIn(BaseModel):
    puzzle_id: str
    result: str = "revealed"
    elapsed_ms: int = Field(0, ge=0)
    hints: int = Field(0, ge=0)
    wrong_moves: int = Field(0, ge=0)
    ply: int = Field(0, ge=0)


@app.post("/api/finish")
def api_finish(body: FinishIn):
    if body.result not in ("revealed", "skipped"):
        raise HTTPException(400, "result must be revealed or skipped")
    puzzle = store.get(body.puzzle_id)
    if not puzzle:
        raise HTTPException(404, "unknown puzzle")
    if body.result == "skipped":
        if body.wrong_moves == 0 and body.hints == 0:
            return {"recorded": None, "themes": sorted(puzzle.get("themes") or [])}
        record = db.record_completion(
            puzzle_id=puzzle["id"],
            pack=puzzle["pack"],
            track=puzzle.get("track"),
            result="missed",
            first_try=False,
            elapsed_ms=body.elapsed_ms,
            hints=body.hints,
            wrong_moves=body.wrong_moves,
            ply=body.ply,
            puzzle_rating=puzzle["rating"],
        )
        return {
            "recorded": record,
            "themes": sorted(puzzle.get("themes") or []),
            "rating": puzzle["rating"],
        }
    record = db.record_completion(
        puzzle_id=puzzle["id"],
        pack=puzzle["pack"],
        track=puzzle.get("track"),
        result="revealed",
        first_try=False,
        elapsed_ms=body.elapsed_ms,
        hints=body.hints,
        wrong_moves=body.wrong_moves,
        ply=body.ply,
        puzzle_rating=puzzle["rating"],
    )
    return {
        "recorded": record,
        "themes": sorted(puzzle.get("themes") or []),
        "rating": puzzle["rating"],
        "note_after": admin_state.get_note(puzzle["id"])["after"],
    }


@app.get("/api/hint")
def api_hint(puzzle_id: str, ply: int = 0):
    puzzle = store.get(puzzle_id)
    if not puzzle:
        raise HTTPException(404, "unknown puzzle")
    try:
        return game.hint(puzzle, ply)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@app.get("/api/solution")
def api_solution(puzzle_id: str, ply: int = 0):
    puzzle = store.get(puzzle_id)
    if not puzzle:
        raise HTTPException(404, "unknown puzzle")
    try:
        return {"moves": game.solution(puzzle, ply)}
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@app.get("/api/analysis")
def api_analysis(puzzle_id: str, ply: int = 0):
    puzzle = store.get(puzzle_id)
    if not puzzle:
        raise HTTPException(404, "unknown puzzle")
    try:
        return game.analysis_links(puzzle, ply)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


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


@app.post("/api/session")
def api_session(body: SessionIn):
    sid = db.record_session(
        pack=body.pack,
        track=body.track,
        mode=body.mode,
        started_at=body.started_at,
        total=body.total,
        solved=body.solved,
        first_try=body.first_try,
        assisted=body.assisted,
        elapsed_ms=body.elapsed_ms,
    )
    return {"id": sid}


@app.get("/api/export")
def api_export():
    payload = db.export_all()
    response = JSONResponse(payload)
    response.headers["Content-Disposition"] = (
        'attachment; filename="chess-tactics-progress.json"'
    )
    return response


@app.post("/api/import")
async def api_import(request: Request):
    try:
        payload = await request.json()
        counts = db.import_all(payload)
    except json.JSONDecodeError as exc:
        raise HTTPException(400, "invalid JSON") from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"imported": counts, "rating": db.user_rating()}


class ResetIn(BaseModel):
    confirm: str


@app.post("/api/reset")
def api_reset(body: ResetIn):
    if body.confirm != "RESET":
        raise HTTPException(400, "confirmation required")
    db.reset()
    return {"ok": True, "rating": db.user_rating()}
