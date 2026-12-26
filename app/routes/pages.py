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
    return render(request, "home.html", active="home")


@router.get("/visualize", response_class=HTMLResponse,
            dependencies=[Depends(require_feature(features.VISUALIZE))])
def visualize_hub(request: Request):
    return render(
        request,
        "visualize_hub.html",
        active="visualize",
        overview=views.visualize_overview(),
    )


@router.get("/visualize/play", response_class=HTMLResponse,
            dependencies=[Depends(require_feature(features.VISUALIZE))])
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
        payload=payload,
        examples=payload["items"],
    )


@router.get("/visualize/{sub}", response_class=HTMLResponse,
            dependencies=[Depends(require_feature(features.VISUALIZE))])
def visualize_stage(request: Request, sub: int):
    stage_title = packs.VISUALIZE_STAGE_TITLES.get(sub)
    if stage_title is None:
        raise HTTPException(404, "unknown Visualize stage")
    return render(
        request,
        "visualize_stage.html",
        active="visualize",
        sub=sub,
        stage_title=stage_title,
        overview=views.visualize_overview(),
    )


@router.get("/part1", include_in_schema=False)
def legacy_part1_redirect():
    return RedirectResponse("/phase2", status_code=307)


@router.get("/phase2", response_class=HTMLResponse)
def phase2(request: Request):
    return render(request, "hub.html", active="phase2", hub=views.HUBS["phase2"])


@router.get("/phase3", response_class=HTMLResponse)
def phase3(request: Request):
    dash = progress.dashboard(request.app.state.pack_totals)
    return render(
        request,
        "phase3.html",
        sections=views.phase3_overview(dash),
        active="phase3",
    )


@router.get("/phase3/{sub}", response_class=HTMLResponse)
def phase3_sub(request: Request, sub: int):
    pack = packs.PHASE3_PACK_BY_SUB.get(sub)
    if not pack or pack not in store.packs:
        raise HTTPException(404, "unknown Phase 3 section")
    overview = views.phase3_section_sets(pack, progress.all_states())
    return render(
        request,
        "phase3_sets.html",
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
    badge_tone, badge_text = packs.pack_badge(norm_pack, set_no, mode)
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
        back_url=packs.pack_back_url(norm_pack),
        badge_tone=badge_tone,
        badge_text=badge_text,
        track_labels=views.track_labels(),
        active=_play_nav(norm_pack),
    )


@router.get("/review", response_class=HTMLResponse)
def review(request: Request):
    return render(request, "hub.html", active="review", hub=views.HUBS["review"])


@router.get("/stats", response_class=HTMLResponse)
def stats(request: Request):
    return render(request, "hub.html", active="stats", hub=views.HUBS["stats"])


@router.get("/analysis", response_class=HTMLResponse)
def category_analysis(request: Request):
    p2_entries = store.entries(packs.P2_1)
    all_entries = [e for key in packs.CURRICULUM_PACKS for e in store.entries(key)]
    report = build_category_analysis(p2_entries, all_entries)
    return render(request, "analysis.html", report=report, active="stats")


@router.get("/settings", response_class=HTMLResponse)
def settings(request: Request):
    return render(request, "settings.html", manifest=store.manifest, active="settings")
