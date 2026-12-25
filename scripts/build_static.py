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
from app.services import deck, views
from app.templating import APP_DIR, render_html
from tactics.analysis import build_report as build_category_analysis
from tactics.config import PART1_TRACKS, ROOT

EXPORT_PACKS = (*packs.PHASE1_PACKS, packs.PRE, *packs.CURRICULUM_PACKS, *packs.PHASE_V_PACKS)
ADMIN_STATIC_FILES = {
    Path("js/admin.js"),
    Path("js/admin_phase1.js"),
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
        "rating": 1500,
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
    skip_visualize = not features.enabled("visualize")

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
    track_labels = {t.key: t.label for t in PART1_TRACKS}
    track_labels["extra"] = "Extra tactics"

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
    phase1_chapters_json = {}
    phase1_summary_meta = []
    phase1_cards = []
    for ch in chapters:
        ex_ratings = [e["rating"] for e in ch.get("examples", [])]
        concepts = ch.get("concepts", [])
        examples = ch.get("examples", [])
        phase1_chapters_json[ch["track"]] = {
            "track": ch["track"],
            "title": ch["title"],
            "examples": examples,
        }
        info = {
            "track": ch["track"],
            "chapter_index": ch["chapter_index"],
            "title": ch["title"],
            "tagline": ch["tagline"],
            "concept_count": len(concepts),
            "all_approved": True,
            "example_count": len(examples),
            "done_count": 0,
            "min_rating": min(ex_ratings) if ex_ratings else 800,
            "max_rating": max(ex_ratings) if ex_ratings else 1900,
        }
        phase1_summary_meta.append(
            {
                "track": info["track"],
                "title": info["title"],
                "example_count": info["example_count"],
                "min_rating": info["min_rating"],
                "max_rating": info["max_rating"],
            }
        )
        phase1_cards.append(info)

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
    learn_total = sum(len(ch.get("examples", [])) for ch in chapters)
    p1_tagged_total = phase1_totals.get(packs.P1_TAGGED, 0)
    p1_mixed_total = phase1_totals.get(packs.P1_MIXED, 0)
    p1_total = learn_total + p1_tagged_total + p1_mixed_total
    p3_total = sum(pack_totals.get(k, 0) for k in packs.PHASE3_PACKS)

    home_cards = [
        {
            "key": "phase1",
            "title": "Thematic Learning",
            "subtitle": "13 chapters and drills",
            "href": "/phase1",
            "progress": {"attempted": 0, "total": p1_total},
            "meta": {"actual_lo": 800, "actual_hi": 1900, "count": p1_total},
        },
        {
            "key": "phase2",
            "title": "Thematic Practice",
            "subtitle": "1000 puzzles · 13 tracks",
            "href": "/phase2",
            "progress": d["per_pack"].get(packs.P2_1, {}),
            "meta": store.meta(packs.P2_1),
        },
        {
            "key": "phase3",
            "title": "Apply the Concepts",
            "subtitle": "3000+ puzzles",
            "href": "/phase3",
            "progress": {"attempted": 0, "total": p3_total},
            "meta": {"count": p3_total},
        },
    ]
    pre_enabled = packs.PRE in store.packs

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

    _emit("index.html", _page("home.html", d=d, cards=home_cards, active="home"))

    if features.enabled("visualize"):
        _write_json(data_dir / "visualize_v.json", views.visualize_bundle())
        v_overview = views.visualize_overview()
        _emit(
            "visualize/index.html",
            _page(
                "visualize_hub.html",
                d=d,
                active="visualize",
                overview=v_overview,
            ),
        )
        for sub, stage_title in ((0, "Trial"), (1, "Elementary"), (2, "Advanced")):
            _emit(
                f"visualize/{sub}/index.html",
                _page(
                    "visualize_stage.html",
                    d=d,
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
                d=d,
                active="visualize",
                payload={"pack": None, "tracked": False, "show_tags": False,
                         "can_show_tag": False, "lock_depth": True,
                         "title": "Visualize", "subtitle": "", "items": []},
                examples=[],
            ),
        )

    if pre_enabled:
        _emit(
            "prealignment/index.html",
            _page(
                "prealignment.html",
                d=d,
                active="pre",
                **views.prealignment_overview({}),
            ),
        )

    _emit(
        "phase1/index.html",
        _page(
            "phase1.html",
            chapters=phase1_cards,
            learn_completed=0,
            learn_total=learn_total,
            tagged={"total": p1_tagged_total, "solved": 0, "mistakes": 0},
            mixed={"total": p1_mixed_total, "solved": 0, "mistakes": 0},
            tagged_meta=store.meta(packs.P1_TAGGED) if packs.P1_TAGGED in store.packs else {},
            mixed_meta=store.meta(packs.P1_MIXED) if packs.P1_MIXED in store.packs else {},
            active="phase1",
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

    labels_map = {t.key: t for t in PART1_TRACKS}
    p2_tracks = [
        {
            **item,
            "note": getattr(labels_map.get(item["key"]), "note", ""),
            "min_rating": track_meta.get(item["key"], {}).get("min_rating"),
            "max_rating": track_meta.get(item["key"], {}).get("max_rating"),
            "solved": 0,
            "attempted": 0,
            "mistakes": 0,
        }
        for item in store.track_labels()
    ]
    _emit(
        "phase2/index.html",
        _page(
            "phase2.html",
            d=d,
            tracks=p2_tracks,
            merged={"total": pack_totals.get(packs.P2_1, 0), "solved": 0, "attempted": 0, "mistakes": 0},
            meta=store.meta(packs.P2_1),
            active="phase2",
        ),
    )

    _emit(
        "phase3/index.html",
        _page("phase3.html", d=d, sections=views.phase3_overview(d), active="phase3"),
    )
    for sub, p_key in ((1, packs.P3_1), (2, packs.P3_2), (3, packs.P3_3)):
        if p_key in store.packs:
            _emit(
                f"phase3/{sub}/index.html",
                _page(
                    "phase3_sets.html",
                    d=d,
                    sub=sub,
                    active="phase3",
                    **views.phase3_section_sets(p_key, {}),
                ),
            )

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
            track_labels=track_labels,
            active="phase2",
        ),
    )
    _emit(
        "review/index.html",
        _page("review.html", d=d, mistakes=[], solved_rows=[], active="review"),
    )
    _emit(
        "stats/index.html",
        _page(
            "stats.html",
            d=d,
            labels=track_labels,
            track_totals={t["key"]: t["count"] for t in store.track_labels()},
            manifest=store.manifest,
            active="stats",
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
