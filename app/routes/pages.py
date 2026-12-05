"""Server-rendered pages."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import HTMLResponse

from app import features, progress
from app.content.store import store
from app.deps import require_feature
from app.domain import packs
from app.services import deck, views
from app.templating import render
from tactics.analysis import build_report as build_category_analysis

router = APIRouter()


def _dashboard(request: Request) -> dict:
    return progress.dashboard(request.app.state.pack_totals)


def _play_nav(pack: str | None) -> str:
    """Which sidebar entry is highlighted while playing ``pack``."""
    if packs.is_phase0(pack):
        return "phase0"
    return pack or "review"


@router.get("/", response_class=HTMLResponse)
def home(request: Request):
    dash = _dashboard(request)
    cards = views.home_cards(dash, request.app.state.phase0_totals)
    return render(request, "home.html", d=dash, cards=cards, active="home")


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


@router.get("/part1", response_class=HTMLResponse)
def part1(request: Request):
    dash = _dashboard(request)
    tracks, merged = views.part1_overview(
        dash, request.app.state.track_meta, request.app.state.pack_totals[packs.P1]
    )
    return render(
        request,
        "part1.html",
        d=dash,
        tracks=tracks,
        merged=merged,
        meta=store.meta(packs.P1),
        active="part1",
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
    title, subtitle, set_no = deck.heading(mode, pack, track, set_no)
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
        track_labels=views.track_labels(),
        active=_play_nav(pack),
    )


@router.get("/review", response_class=HTMLResponse)
def review(request: Request):
    return render(
        request,
        "review.html",
        d=_dashboard(request),
        mistakes=views.review_rows(progress.mistakes(400)),
        solved_rows=views.review_rows(progress.solved_list(400)),
        active="review",
    )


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
    p1_entries = store.entries(packs.P1)
    all_entries = [e for key in packs.CURRICULUM_PACKS for e in store.entries(key)]
    report = build_category_analysis(p1_entries, all_entries)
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
