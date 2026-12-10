"""Build the Phase 3 books (3.1 Daily Mixed Sets, 3.2 Mixed Ladder, 3.3 Final Practice Test).

Writes A4 PDFs. Board diagrams come from python-chess; Edge or Chrome prints the HTML.

    python -m scripts.build_phase3_book
    python -m scripts.build_phase3_book --part 1 --theme newspaper --keep-html
    python -m scripts.build_phase3_book --part 3 --out books/phase3-3-final-test.pdf
"""
from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from pathlib import Path

from app.domain.packs import set_label
from scripts.book_common import (
    PIECES_CHOICES,
    THEMES,
    Exercise,
    default_themed_path,
    esc,
    puzzle_line,
    self_check,
    sheet_html,
    solution_row,
    span_text,
    wrap_document,
    write_and_print,
)
from tactics.config import PACK_FILES, ROOT

PHASE3_CSS = """
.back h3 {
  font-size: 9.5pt;
  margin: 2.5mm 0 0.8mm;
  color: #8a6a3b;
  break-after: avoid;
}
"""


@dataclass
class PuzzleSet:
    index: int
    min_rating: int
    max_rating: int
    exercises: list[Exercise]


@dataclass(frozen=True)
class VolumeSpec:
    part: int
    pack_key: str
    title: str
    subtitle: str
    filename: str
    hide_ratings: bool
    description: str


VOLUMES = {
    1: VolumeSpec(
        part=1,
        pack_key="p3_1",
        title="Phase 3.1 · Daily Mixed Sets",
        subtitle="180 daily sets of 5–7 puzzles (1,101 total, 1200–2500), themes hidden.",
        filename="phase3-1-daily-sets.pdf",
        hide_ratings=False,
        description=(
            "Each page holds one daily set of 5 to 7 mixed-theme puzzles arranged in ascending "
            "rating order. Themes stay hidden so you practise recognising motifs in open play."
        ),
    ),
    2: VolumeSpec(
        part=2,
        pack_key="p3_2",
        title="Phase 3.2 · Mixed Ladder",
        subtitle="A 3-puzzle Starter Set and 122 sets of 9 (1,101 puzzles, 1500–2400).",
        filename="phase3-2-mixed-ladder.pdf",
        hide_ratings=False,
        description=(
            "Begin with the Starter Set, then solve one nine-puzzle mixed set per page. "
            "Themes stay hidden so you can practise recognising tactical motifs."
        ),
    ),
    3: VolumeSpec(
        part=3,
        pack_key="p3_3",
        title="Phase 3.3 · Final Practice Test",
        subtitle="A 3-puzzle Starter Set and 122 sets of 9 (1,101 puzzles).",
        filename="phase3-3-final-test.pdf",
        hide_ratings=True,
        description=(
            "Begin with the Starter Set, then solve one nine-puzzle test set per page. "
            "Themes and ratings stay hidden on the exercise pages. Check ratings in the solutions."
        ),
    ),
}


def build_sets(pack_key: str) -> list[PuzzleSet]:
    raw = json.loads(PACK_FILES[pack_key].read_text(encoding="utf-8"))["puzzles"]
    ordered = sorted(raw, key=lambda p: (p.get("set_index", 0), p.get("set_position", 0)))
    by_set: dict[int, list[dict]] = {}
    for puzzle in ordered:
        by_set.setdefault(int(puzzle.get("set_index", 0)), []).append(puzzle)

    sets: list[PuzzleSet] = []
    number = 1
    for set_index in sorted(by_set):
        exercises: list[Exercise] = []
        for puzzle in by_set[set_index]:
            exercises.append(
                Exercise(
                    number=number,
                    fen=puzzle["start_fen"],
                    san=puzzle_line(puzzle),
                    kind="mixed",
                    puzzle_id=puzzle["id"],
                    rating=int(puzzle["rating"]),
                )
            )
            number += 1
        ratings = [ex.rating for ex in exercises]
        sets.append(
            PuzzleSet(
                index=set_index,
                min_rating=min(ratings),
                max_rating=max(ratings),
                exercises=exercises,
            )
        )
    return sets


def _contents_grouped(spec: VolumeSpec, sets: list[PuzzleSet]) -> str:
    """Summarise set ranges on the opening page."""
    groups = []
    if sets and set_label(spec.pack_key, sets[0].index) == "Starter Set":
        groups.append(("Starter Set", sets[:1]))
        sets = sets[1:]
    for offset in range(0, len(sets), 30):
        group = sets[offset : offset + 30]
        first, last = group[0].index, group[-1].index
        label = f"Sets {first}–{last}" if first != last else f"Set {first}"
        groups.append((label, group))

    rows = []
    for label, group in groups:
        all_ex = [ex for s in group for ex in s.exercises]
        rating_col = (
            ""
            if spec.hide_ratings
            else f"<td class='nums'>{min(s.min_rating for s in group)}–{max(s.max_rating for s in group)}</td>"
        )
        rows.append(
            f"<tr><td>{esc(label)}</td>"
            f"<td class='nums'>{len(all_ex)}</td>"
            f"{rating_col}"
            f"<td class='nums'>{esc(span_text(all_ex))}</td></tr>"
        )
    rating_th = "" if spec.hide_ratings else "<th class='nums'>Rating</th>"
    return (
        "<table class='contents'>"
        f"<thead><tr><th>Section</th><th class='nums'>Puzzles</th>{rating_th}<th class='nums'>Exercises</th></tr></thead>"
        f"<tbody>{''.join(rows)}</tbody></table>"
    )


def _set_detail(s: PuzzleSet, hide_ratings: bool) -> str:
    if hide_ratings:
        return f"{len(s.exercises)} puzzles · {span_text(s.exercises)}"
    return f"{len(s.exercises)} puzzles · {s.min_rating}–{s.max_rating} · {span_text(s.exercises)}"


def _set_sheets(spec: VolumeSpec, sets: list[PuzzleSet], theme_name: str, pieces: str) -> str:
    return "".join(
        sheet_html(
            spec.title,
            f"Set {s.index} of {len(sets)}" if spec.part == 1 else set_label(spec.pack_key, s.index),
            _set_detail(s, spec.hide_ratings),
            s.exercises,
            theme_name=theme_name,
            pieces=pieces,
        )
        for s in sets
    )


def _solutions_html(spec: VolumeSpec, sets: list[PuzzleSet]) -> str:
    parts = [
        '<article class="back">',
        "<h1>Solutions</h1>",
        "<p class='lead'>Move 1 is the side to move on the diagram. "
        "The moves in between are the opponent’s replies, and each problem’s rating is in parentheses. "
        "This is the stored main line; another mate can also be a solve in the app.</p>",
    ]
    for s in sets:
        parts.append(f"<h3>{esc(set_label(spec.pack_key, s.index))}</h3>")
        parts.extend(solution_row(item) for item in s.exercises)
    parts.append("</article>")
    return "".join(parts)


def render_html(
    spec: VolumeSpec,
    sets: list[PuzzleSet],
    theme_name: str = "classic",
    pieces: str = "cburnett",
) -> str:
    kicker, _, main_heading = spec.title.partition(" · ")
    body = [
        "<article class='front'>",
        "<p class='series'>Chess Tactics Player</p>",
        f"<h1>{esc(kicker)}<br>{esc(main_heading)}</h1>",
        f"<p class='tagline'>{esc(spec.subtitle)}</p>",
        "<h2>How to use this book</h2>",
        f"<p>{esc(spec.description)}</p>",
        "<p>An open white dot means White to move; a filled black dot means Black. "
        "Calculate the full line before turning to the back—wrong tries in the app can be "
        "retried, so on paper take your time before checking.</p>",
        "<p>In the solutions at the back, move 1 is always the side to move and each puzzle’s "
        "rating appears in parentheses beside the line.</p>",
        _contents_grouped(spec, sets),
        "</article>",
    ]
    body.append(_set_sheets(spec, sets, theme_name=theme_name, pieces=pieces))
    body.append(_solutions_html(spec, sets))
    return wrap_document(spec.title, spec.title, "".join(body), theme_name=theme_name, extra_css=PHASE3_CSS)


def build_volume(part: int, out_path: Path, keep_html: bool, theme_name: str, pieces: str) -> None:
    spec = VOLUMES[part]
    sets = build_sets(spec.pack_key)
    document = render_html(spec, sets, theme_name=theme_name, pieces=pieces)
    out, pages, kept = write_and_print(document, out_path, keep_html, out_path.with_suffix(".html").name)
    total = sum(len(s.exercises) for s in sets)
    print(
        f"Wrote {out} ({out.stat().st_size // 1024} KB, {pages} pages, {theme_name}/{pieces}): "
        f"{len(sets)} sets, {total} exercises."
    )
    if kept:
        print(f"HTML kept at {kept}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--part",
        choices=("1", "2", "3", "all"),
        default="all",
        help="Which Phase 3 volume to build (default: all).",
    )
    parser.add_argument("--theme", choices=tuple(THEMES), default="classic", help="Visual theme (default: classic).")
    parser.add_argument("--pieces", choices=PIECES_CHOICES, default="cburnett", help="Piece set (default: cburnett).")
    parser.add_argument("--out-dir", type=Path, default=ROOT / "books")
    parser.add_argument("--out", type=Path, help="Explicit PDF output path (only when --part is 1, 2, or 3).")
    parser.add_argument("--keep-html", action="store_true", help="Also write the print HTML next to each PDF.")
    args = parser.parse_args()
    if args.out and args.part == "all":
        raise SystemExit("--out requires a single --part (1, 2, or 3); use --out-dir for all.")
    self_check()
    parts = [1, 2, 3] if args.part == "all" else [int(args.part)]
    for part in parts:
        target = args.out if args.out else default_themed_path(args.out_dir / VOLUMES[part].filename, args.theme)
        build_volume(part, target, args.keep_html, args.theme, args.pieces)


if __name__ == "__main__":
    main()
