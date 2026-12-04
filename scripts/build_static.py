"""Build a 100% static, non-admin site bundle in ``dist/`` for GitHub Pages."""
from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path

from app import admin_state
from app.data import PackStore
from app.templating import APP_DIR, render_html
from tactics.analysis import build_report as build_category_analysis
from tactics.config import PART1_TRACKS, ROOT

EXPORT_PACKS = ("p0_tagged", "p0_mixed", "pre", "p1", "p2", "p3")
ADMIN_STATIC_FILES = {
    Path("js/admin.js"),
    Path("js/admin_phase0.js"),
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
                "first_try": 0,
                "mistakes": 0,
                "revealed": 0,
            }
            for key, total in pack_totals.items()
        },
        "per_track": {},
        "solved": 0,
        "attempted": 0,
        "mistakes": 0,
        "due": 0,
        "mastered": 0,
        "attempts": 0,
        "accuracy": None,
        "first_try_rate": None,
        "total_time_ms": 0,
        "rating_history": [],
        "sessions": [],
        "recent": [],
    }


def _copy_static(dest_static: Path) -> None:
    src_static = APP_DIR / "static"

    def _ignore(directory: str, names: list[str]) -> list[str]:
        rel_dir = Path(directory).relative_to(src_static)
        ignored = []
        for name in names:
            rel = rel_dir / name if rel_dir != Path(".") else Path(name)
            if rel in ADMIN_STATIC_FILES:
                ignored.append(name)
        return ignored

    shutil.copytree(src_static, dest_static, ignore=_ignore)


def _serialize_puzzle(entry: dict) -> dict:
    note = admin_state.get_note(entry["id"])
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
    store = PackStore().load()

    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / ".nojekyll").write_text("", encoding="utf-8")

    _copy_static(out_dir / "static")

    pack_totals = {
        key: len(store.entries(key))
        for key in ("pre", "p1", "p2", "p3")
        if key in store.packs
    }
    phase0_totals = {
        key: len(store.packs[key]["puzzles"])
        for key in ("p0_tagged", "p0_mixed")
        if key in store.packs
    }
    track_meta = {
        t["key"]: t
        for t in store.manifest.get("report", {}).get("part1", {}).get("tracks", [])
    }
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

    chapters = store.phase0_chapters()
    phase0_chapters_json = {}
    phase0_summary_meta = []
    phase0_cards = []
    for ch in chapters:
        ex_ratings = [e["rating"] for e in ch.get("examples", [])]
        concepts = ch.get("concepts", [])
        examples = ch.get("examples", [])
        phase0_chapters_json[ch["track"]] = {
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
        phase0_summary_meta.append(
            {
                "track": info["track"],
                "title": info["title"],
                "example_count": info["example_count"],
                "min_rating": info["min_rating"],
                "max_rating": info["max_rating"],
            }
        )
        phase0_cards.append(info)

    _write_json(data_dir / "phase0_chapters.json", phase0_chapters_json)
    _write_json(
        data_dir / "meta.json",
        {
            "pack_totals": pack_totals,
            "phase0_totals": phase0_totals,
            "pack_meta": {
                k: store.meta(k) for k in EXPORT_PACKS if k in store.packs
            },
            "track_meta": track_meta,
            "track_labels": track_labels,
            "phase0_summary": phase0_summary_meta,
        },
    )

    d = _empty_dashboard(pack_totals)
    learn_total = sum(len(ch.get("examples", [])) for ch in chapters)
    p0_tagged_total = phase0_totals.get("p0_tagged", 0)
    p0_mixed_total = phase0_totals.get("p0_mixed", 0)
    p0_total = learn_total + p0_tagged_total + p0_mixed_total

    home_cards = [
        {
            "key": "p0",
            "title": "Thematic Learning",
            "subtitle": f"{len(chapters)} chapters",
            "blurb": "",
            "href": "/phase0",
            "progress": {"solved": 0, "total": p0_total},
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

    pre_meta = store.meta("pre") if "pre" in store.packs else {}
    pre_limit = pre_meta.get("time_limit_seconds", 600)
    pre_sets = []
    if "pre" in store.packs:
        for info in store.pre_sets():
            pre_sets.append(
                {
                    **info,
                    "number": info["set_index"],
                    "solved": 0,
                    "attempted": 0,
                    "mistakes": 0,
                    "seconds_per_puzzle": pre_limit,
                    "total_seconds": pre_limit * info["count"],
                }
            )
    pre_total = sum(item["count"] for item in pre_sets)
    _emit(
        "prealignment/index.html",
        _page(
            "prealignment.html",
            d=d,
            sets=pre_sets,
            merged={
                "total": pre_total,
                "solved": 0,
                "attempted": 0,
                "mistakes": 0,
            },
            next_set=1,
            meta=pre_meta,
            active="pre",
        ),
    )

    _emit(
        "phase0/index.html",
        _page(
            "phase0.html",
            chapters=phase0_cards,
            learn_completed=0,
            learn_total=learn_total,
            tagged={"total": p0_tagged_total, "solved": 0, "mistakes": 0},
            mixed={"total": p0_mixed_total, "solved": 0, "mistakes": 0},
            tagged_meta=store.meta("p0_tagged") if "p0_tagged" in store.packs else {},
            mixed_meta=store.meta("p0_mixed") if "p0_mixed" in store.packs else {},
            active="phase0",
        ),
    )

    _emit(
        "phase0/chapters/index.html",
        _page("phase0_chapters.html", chapters=phase0_cards, active="phase0"),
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
            f"phase0/{ch['track']}/index.html",
            _page(
                "phase0_lesson.html",
                chapter=ch,
                public_examples=public_examples,
                completed_ids=[],
                prev_ch=prev_ch,
                next_ch=next_ch,
                active="phase0",
            ),
        )

    labels_map = {t.key: t for t in PART1_TRACKS}
    p1_tracks = [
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
        "part1/index.html",
        _page(
            "part1.html",
            d=d,
            tracks=p1_tracks,
            merged={"total": pack_totals.get("p1", 0), "solved": 0, "attempted": 0, "mistakes": 0},
            meta=store.meta("p1"),
            active="part1",
        ),
    )
    _emit(
        "play/index.html",
        _page(
            "play.html",
            title="All Part 1",
            subtitle="All Part 1 tracks interleaved by ascending rating.",
            pack="p1",
            track="all",
            mode=None,
            filter="all",
            start="",
            track_labels=track_labels,
            active="p1",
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

    p1_entries = store.entries("p1")
    all_entries = [
        e for key in ("p1", "p2", "p3") if key in store.packs for e in store.entries(key)
    ]
    report = build_category_analysis(p1_entries, all_entries)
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
