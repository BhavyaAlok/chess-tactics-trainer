"""Server-rendered pages."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from app import features, progress
from app.content.store import store
from app.deps import require_feature
from app.domain import packs
from app.services import deck, views
from app.templating import render
from tactics.analysis import build_report as build_category_analysis

router = APIRouter()

PHASE3_PACK_BY_SUB = {
    1: packs.P3_1,
    2: packs.P3_2,
    3: packs.P3_3,
}


def _dashboard(request: Request) -> dict:
    return progress.dashboard(request.app.state.pack_totals)


def _play_nav(pack: str | None) -> str:
    """Which sidebar entry is highlighted while playing ``pack``."""
    pack = packs.normalize_pack(pack)
    if packs.is_phase1(pack):
        return "phase1"
    if pack == packs.P2_1:
        return "phase2"
    if packs.is_phase3(pack):
        return "phase3"
    return pack or "review"


@router.get("/", response_class=HTMLResponse)
def home(request: Request):
    dash = _dashboard(request)
    cards = views.home_cards(dash, request.app.state.phase1_totals)
    return render(request, "home.html", d=dash, cards=cards, active="home")


VISUALIZE_STAGE_TITLES = {
    0: "Trial",
    1: "Elementary",
    2: "Advanced",
}


@router.get("/visualize", response_class=HTMLResponse,
            dependencies=[Depends(require_feature("visualize"))])
def visualize_hub(request: Request):
    return render(
        request,
        "visualize_hub.html",
        active="visualize",
        d=_dashboard(request),
        overview=views.visualize_overview(),
    )


@router.get("/visualize/play", response_class=HTMLResponse,
            dependencies=[Depends(require_feature("visualize"))])
def visualize_play(
    request: Request,
    pack: str = "pv_0",
    track: str | None = None,
    set_no: int | None = Query(None, alias="set"),
):
    payload = views.visualize_play_payload(pack, track, set_no)
    if not payload["items"]:
        raise HTTPException(404, "unknown visualize deck")
    return render(
        request,
        "visualize.html",
        active="visualize",
        d=_dashboard(request),
        payload=payload,
        examples=payload["items"],
    )


@router.get("/visualize/{sub}", response_class=HTMLResponse,
            dependencies=[Depends(require_feature("visualize"))])
def visualize_stage(request: Request, sub: int):
    stage_title = VISUALIZE_STAGE_TITLES.get(sub)
    if stage_title is None:
        raise HTTPException(404, "unknown Visualize stage")
    return render(
        request,
        "visualize_stage.html",
        active="visualize",
        d=_dashboard(request),
        sub=sub,
        stage_title=stage_title,
        overview=views.visualize_overview(),
    )


@router.get(
    "/prealignment",
    response_class=HTMLResponse,
    dependencies=[Depends(require_feature(features.PREALIGNMENT))],
)
def prealignment(request: Request):
    overview = views.prealignment_overview(progress.all_states())
    return render(
        request, "prealignment.html", d=_dashboard(request), active="pre", **overview
    )


@router.get("/part1", include_in_schema=False)
def legacy_part1_redirect():
    return RedirectResponse("/phase2", status_code=307)


@router.get("/phase2", response_class=HTMLResponse)
def phase2(request: Request):
    dash = _dashboard(request)
    tracks, merged = views.phase2_overview(
        dash, request.app.state.track_meta, request.app.state.pack_totals[packs.P2_1]
    )
    return render(
        request,
        "phase2.html",
        d=dash,
        tracks=tracks,
        merged=merged,
        meta=store.meta(packs.P2_1),
        active="phase2",
    )


@router.get("/phase3", response_class=HTMLResponse)
def phase3(request: Request):
    dash = _dashboard(request)
    return render(
        request,
        "phase3.html",
        d=dash,
        sections=views.phase3_overview(dash),
        active="phase3",
    )


@router.get("/phase3/{sub}", response_class=HTMLResponse)
def phase3_sub(request: Request, sub: int):
    pack = PHASE3_PACK_BY_SUB.get(sub)
    if not pack or pack not in store.packs:
        raise HTTPException(404, "unknown Phase 3 section")
    overview = views.phase3_section_sets(pack, progress.all_states())
    return render(
        request,
        "phase3_sets.html",
        d=_dashboard(request),
        sub=sub,
        active="phase3",
        **overview,
    )


@router.get("/play", response_class=HTMLResponse)
def play(
    request: Request,
    pack: str | None = None,
    track: str | None = None,
    mode: str | None = None,
    filter: str = "all",
    start: str | None = None,
    set_no: int | None = Query(None, alias="set"),
):
    norm_pack = packs.normalize_pack(pack)
    title, subtitle, set_no = deck.heading(mode, norm_pack, track, set_no)
    return render(
        request,
        "play.html",
        title=title,
        subtitle=subtitle,
        pack=norm_pack,
        track=track,
        mode=mode,
        filter=filter,
        start=start or "",
        set_no=set_no or "",
        track_labels=views.track_labels(),
        active=_play_nav(norm_pack),
    )


@router.get("/review", response_class=HTMLResponse)
def review(request: Request):
    return render(request, "review.html", d=_dashboard(request), active="review")


@router.get("/stats", response_class=HTMLResponse)
def stats(request: Request):
    return render(
        request,
        "stats.html",
        d=_dashboard(request),
        labels=views.track_labels(),
        track_totals={t["key"]: t["count"] for t in store.track_labels()},
        manifest=store.manifest,
        active="stats",
    )


@router.get("/analysis", response_class=HTMLResponse)
def category_analysis(request: Request):
    p2_entries = store.entries(packs.P2_1)
    all_entries = [e for key in packs.CURRICULUM_PACKS for e in store.entries(key)]
    report = build_category_analysis(p2_entries, all_entries)
    return render(request, "analysis.html", report=report, active="stats")


@router.get("/settings", response_class=HTMLResponse)
def settings(request: Request):
    return render(
        request,
        "settings.html",
        d=_dashboard(request),
        manifest=store.manifest,
        active="settings",
    )
