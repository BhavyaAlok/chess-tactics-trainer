"""FastAPI app factory for the offline chess tactics trainer."""
from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.staticfiles import StaticFiles

from . import progress
from .content.store import store
from .routes import admin, admin_phase1, learner, pages, phase1, puzzles
from .templating import APP_DIR, ASSET_VERSION, templates

ROUTERS = (
    pages.router,
    puzzles.router,
    learner.router,
    phase1.router,
    admin.router,
    admin_phase1.router,
)
CACHE_REVALIDATE_PREFIXES = ("/static/js/", "/static/css/")


@asynccontextmanager
async def lifespan(app: FastAPI):
    store.load()
    progress.init()
    app.state.pack_totals = store.pack_totals()
    app.state.phase1_totals = store.phase1_totals()
    app.state.track_meta = store.track_meta()
    yield
    progress.close()


def create_app() -> FastAPI:
    app = FastAPI(title="Chess Tactics Player", lifespan=lifespan)

    @app.middleware("http")
    async def static_no_cache(request: Request, call_next):
        response = await call_next(request)
        if request.url.path.startswith(CACHE_REVALIDATE_PREFIXES):
            response.headers.setdefault("Cache-Control", "no-cache")
        return response

    app.mount("/static", StaticFiles(directory=str(APP_DIR / "static")), name="static")
    app.state.templates = templates
    app.state.asset_v = ASSET_VERSION
    for router in ROUTERS:
        app.include_router(router)
    return app


app = create_app()
