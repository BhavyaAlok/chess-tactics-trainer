"""Build a 100% static, non-admin site bundle in ``dist/`` for GitHub Pages."""
from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path

from app import features
from app.content import admin_state
from app.content.store import store
from app.domain import packs
from app.progress.rating import START_RATING
from app.services import deck, views
from app.templating import APP_DIR, render_html
from tactics.analysis import build_report as build_category_analysis
from tactics.config import ROOT

EXPORT_PACKS = (*packs.PHASE1_PACKS, *packs.CURRICULUM_PACKS, *packs.PHASE_V_PACKS)
ADMIN_STATIC_FILES = {
    Path("js/admin.js"),
    Path("js/admin_phase1.js"),
    Path("js/admin_utils.js"),
}


def _write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, separators=(",", ":"), ensure_ascii=False),
        encoding="utf-8",
    )


def _write_html(path: Path, html: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(html, encoding="utf-8")


def _empty_dashboard(pack_totals: dict[str, int]) -> dict:
    return {
        "rating": START_RATING,
        "per_pack": {
            key: {
                "total": total,
                "attempted": 0,
                "solved": 0,
                "mistakes": 0,
            }
            for key, total in pack_totals.items()
        },
        "per_track": {},
        "solved": 0,
        "attempted": 0,
        "mistakes": 0,
        "resolved": 0,
        "accuracy": None,
        "total_time_ms": 0,
        "rating_history": [],
    }


def _copy_static(dest_static: Path) -> None:
    src_static = APP_DIR / "static"
    skip_visualize = not features.enabled(features.VISUALIZE)

    def _ignore(directory: str, names: list[str]) -> list[str]:
        rel_dir = Path(directory).relative_to(src_static)
        ignored = []
        for name in names:
            rel = rel_dir / name if rel_dir != Path(".") else Path(name)
            if rel in ADMIN_STATIC_FILES or (
                skip_visualize and rel in (Path("js/visualize.js"), Path("js/visualize_hub.js"), Path("js/visualize_demo.js"), Path("js/visualize"))
            ):
                ignored.append(name)
        return ignored

    shutil.copytree(src_static, dest_static, ignore=_ignore)


def _serialize_puzzle(entry: dict) -> dict:
    note = admin_state.note_for(entry)
    return {
        "id": entry["id"],
        "pack": entry["pack"],
        "start_fen": entry["start_fen"],
        "moves": list(entry.get("moves") or []),
        "solver_moves": list(entry.get("solver_moves") or []),
        "rating": entry["rating"],
        "themes": sorted(entry.get("themes") or []),
        "track": entry.get("track"),
        "subtheme": entry.get("subtheme"),
        "track_index": entry.get("track_index"),
        "curriculum_index": entry.get("curriculum_index"),
        "ladder_index": entry.get("ladder_index"),
        "deck_index": entry.get("deck_index"),
        "set_index": entry.get("set_index"),
        "set_position": entry.get("set_position"),
        "pre_index": entry.get("pre_index"),
        "game_url": entry.get("game_url") or "",
        "note_before": note["before"],
        "note_after": note["after"],
    }


def build_static(out_dir: Path, base_path: str = "") -> dict[str, int]:
    """Render static HTML, copy public assets, and export pack/lesson JSON."""
    clean_base = base_path.rstrip("/")
    store.load()

    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / ".nojekyll").write_text("", encoding="utf-8")

    _copy_static(out_dir / "static")

    pack_totals = store.pack_totals()
    phase1_totals = store.phase1_totals()
    track_meta = store.track_meta()
    track_labels = views.track_labels()

    data_dir = out_dir / "data"
    for pack in EXPORT_PACKS:
        if pack not in store.packs:
            continue
        entries = [_serialize_puzzle(p) for p in store.ordered(pack)]
        _write_json(
            data_dir / "packs" / f"{pack}.json",
            {"pack": pack, "meta": store.meta(pack), "entries": entries},
        )

    _write_json(data_dir / "trial-pools.json", deck.trial_pools())
    chapters = store.phase1_chapters()
    phase1_chapters_json = {
        ch["track"]: {
            "track": ch["track"],
            "title": ch["title"],
            "examples": ch.get("examples", []),
        }
        for ch in chapters
    }
    phase1_cards = views.phase1_chapter_cards()
    phase1_summary_meta = [
        {
            "track": info["track"],
            "title": info["title"],
            "example_count": info["example_count"],
            "min_rating": info["min_rating"],
            "max_rating": info["max_rating"],
        }
        for info in phase1_cards
    ]

    _write_json(data_dir / "training.json", deck.training_catalog())
    _write_json(data_dir / "phase1_chapters.json", phase1_chapters_json)
    _write_json(
        data_dir / "meta.json",
        {
            "pack_totals": pack_totals,
            "phase1_totals": phase1_totals,
            "phase_v_totals": {
                k: len(store.entries(k)) for k in packs.PHASE_V_PACKS if k in store.packs
            },
            "pack_meta": {
                k: store.meta(k) for k in EXPORT_PACKS if k in store.packs
            },
            "track_meta": track_meta,
            "track_labels": track_labels,
            "phase1_summary": phase1_summary_meta,
            "active_ids": sorted(store.effective_by_id),
            "active_example_ids": sorted(store.learn_examples_by_id),
        },
    )

    d = _empty_dashboard(pack_totals)
    def _page(template: str, **ctx) -> str:
        return render_html(
            template,
            pack_totals=pack_totals,
            base_path=clean_base,
            static_mode=True,
            **ctx,
        )

    pages_written = 0

    def _emit(rel: str, html: str) -> None:
        nonlocal pages_written
        _write_html(out_dir / rel, html)
        pages_written += 1

    _emit("index.html", _page("home.html", active="home"))
    for active, hub in views.HUBS.items():
        _emit(f"{active}/index.html", _page("hub.html", active=active, hub=hub))

    if features.enabled(features.VISUALIZE):
        _write_json(data_dir / "visualize_v.json", views.visualize_bundle())
        v_overview = views.visualize_overview()
        _emit(
            "visualize/index.html",
            _page(
                "visualize_hub.html",
                active="visualize",
                overview=v_overview,
            ),
        )
        for sub, stage_title in packs.VISUALIZE_STAGE_TITLES.items():
            _emit(
                f"visualize/{sub}/index.html",
                _page(
                    "visualize_stage.html",
                    active="visualize",
                    sub=sub,
                    stage_title=stage_title,
                    overview=v_overview,
                ),
            )
        _emit(
            "visualize/play/index.html",
            _page(
                "visualize.html",
                active="visualize",
                payload={"pack": None, "tracked": False, "show_tags": False,
                         "can_show_tag": False, "lock_depth": True,
                         "title": "Visualize", "subtitle": "", "items": []},
                examples=[],
            ),
        )


    _emit(
        "phase1/chapters/index.html",
        _page("phase1_chapters.html", chapters=phase1_cards, active="phase1"),
    )

    for idx, ch in enumerate(chapters):
        prev_ch = chapters[idx - 1] if idx > 0 else None
        next_ch = chapters[idx + 1] if idx + 1 < len(chapters) else None
        public_examples = [
            {
                "id": ex["id"],
                "track": ex["track"],
                "example_index": ex["example_index"],
                "start_fen": ex["start_fen"],
                "orientation": ex["orientation"],
                "solver_moves_count": len(ex["solver_moves"]),
                "themes": ex["themes"],
                "completed": False,
            }
            for ex in ch.get("examples", [])
        ]
        _emit(
            f"phase1/{ch['track']}/index.html",
            _page(
                "phase1_lesson.html",
                chapter=ch,
                public_examples=public_examples,
                completed_ids=[],
                prev_ch=prev_ch,
                next_ch=next_ch,
                active="phase1",
            ),
        )


    _emit(
        "phase3/index.html",
        _page("phase3.html", sections=views.phase3_overview(d), active="phase3"),
    )
    for sub, p_key in packs.PHASE3_PACK_BY_SUB.items():
        if p_key in store.packs:
            _emit(
                f"phase3/{sub}/index.html",
                _page(
                    "phase3_sets.html",
                    sub=sub,
                    active="phase3",
                    **views.phase3_section_sets(p_key, {}),
                ),
            )

    badge_tone, badge_text = packs.pack_badge(packs.P2_1)
    _emit(
        "play/index.html",
        _page(
            "play.html",
            title="All Thematic Practice",
            subtitle="All tracks interleaved by ascending rating.",
            pack=packs.P2_1,
            track="all",
            mode=None,
            filter="all",
            start="",
            set_no="",
            back_url=packs.pack_back_url(packs.P2_1),
            badge_tone=badge_tone,
            badge_text=badge_text,
            track_labels=track_labels,
            active="phase2",
        ),
    )

    p2_entries = store.entries(packs.P2_1)
    all_entries = [
        e for key in packs.CURRICULUM_PACKS if key in store.packs for e in store.entries(key)
    ]
    report = build_category_analysis(p2_entries, all_entries)
    _emit("analysis/index.html", _page("analysis.html", report=report, active="stats"))
    _emit(
        "settings/index.html",
        _page("settings.html", d=d, manifest=store.manifest, active="settings"),
    )

    return {"pages": pages_written, "chapters": len(chapters)}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--out",
        default=str(ROOT / "dist"),
        help="Output directory for the generated static site (default: dist/)",
    )
    parser.add_argument(
        "--base-path",
        default="",
        help="URL prefix when hosted under a subpath (e.g. /chess-tactics-player)",
    )
    args = parser.parse_args()
    summary = build_static(Path(args.out), base_path=args.base_path)
    print(f"Built static site into {args.out} ({summary['pages']} pages)")


if __name__ == "__main__":
    main()
