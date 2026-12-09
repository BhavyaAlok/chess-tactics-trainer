"""Build the Phase 2 book: 1,000 thematic practice puzzles across 13 category ladders.

Writes an A4 PDF. Board diagrams come from python-chess; Edge or Chrome prints the HTML.

    python -m scripts.build_phase2_book
    python -m scripts.build_phase2_book --theme newspaper --keep-html
"""
from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from pathlib import Path

from scripts.book_common import (
    PIECES_CHOICES,
    THEMES,
    Exercise,
    chunks,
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
from tactics.config import PACK_FILES, PART1_TRACKS, ROOT

SUBTHEME_LABELS = {
    sub.key: sub.label
    for track in PART1_TRACKS
    for sub in track.sub_buckets
}


@dataclass
class TrackSection:
    index: int
    key: str
    label: str
    note: str
    min_rating: int
    max_rating: int
    exercises: list[Exercise]


def build_tracks() -> list[TrackSection]:
    raw = json.loads(PACK_FILES["p2_1"].read_text(encoding="utf-8"))["puzzles"]
    by_track: dict[str, list[dict]] = {}
    for puzzle in raw:
        by_track.setdefault(puzzle.get("track") or "", []).append(puzzle)

    sections: list[TrackSection] = []
    number = 1
    for index, track in enumerate(PART1_TRACKS, start=1):
        items = sorted(
            by_track.get(track.key, []),
            key=lambda p: (p.get("track_index", 0), p.get("rating", 0)),
        )
        exercises: list[Exercise] = []
        for puzzle in items:
            sub = puzzle.get("subtheme") or ""
            tag = SUBTHEME_LABELS.get(sub, "") if track.sub_buckets else ""
            exercises.append(
                Exercise(
                    number=number,
                    fen=puzzle["start_fen"],
                    san=puzzle_line(puzzle),
                    kind="practice",
                    puzzle_id=puzzle["id"],
                    rating=int(puzzle["rating"]),
                    tag=tag,
                )
            )
            number += 1
        ratings = [ex.rating for ex in exercises]
        sections.append(
            TrackSection(
                index=index,
                key=track.key,
                label=track.label,
                note=track.note,
                min_rating=min(ratings),
                max_rating=max(ratings),
                exercises=exercises,
            )
        )
    return sections


def _contents(sections: list[TrackSection]) -> str:
    rows = []
    for sec in sections:
        rows.append(
            f"<tr><td>{sec.index}</td><td>{esc(sec.label)}</td>"
            f"<td class='nums'>{len(sec.exercises)}</td>"
            f"<td class='nums'>{sec.min_rating}–{sec.max_rating}</td>"
            f"<td class='nums'>{esc(span_text(sec.exercises))}</td></tr>"
        )
    return (
        "<table class='contents'>"
        "<thead><tr><th></th><th>Track</th><th class='nums'>Count</th>"
        "<th class='nums'>Rating</th><th class='nums'>Exercises</th></tr></thead>"
        f"<tbody>{''.join(rows)}</tbody></table>"
    )


def _track_sheets(sec: TrackSection, total_tracks: int, theme_name: str, pieces: str) -> str:
    groups = chunks(sec.exercises, 9)
    sheets = []
    for group_index, group in enumerate(groups, start=1):
        detail = (
            f"{len(sec.exercises)} puzzles · {sec.min_rating}–{sec.max_rating} · "
            f"{span_text(group)} · sheet {group_index} of {len(groups)}"
        )
        sheets.append(
            sheet_html(
                f"Phase 2 · Track {sec.index} of {total_tracks}",
                f"{sec.index} · {sec.label}",
                detail,
                group,
                theme_name=theme_name,
                pieces=pieces,
            )
        )
    return "".join(sheets)


def _solutions_html(sections: list[TrackSection]) -> str:
    parts = [
        '<article class="back">',
        "<h1>Solutions</h1>",
        "<p class='lead'>Move 1 is the side to move on the diagram. "
        "The moves in between are the opponent’s replies, and each problem’s rating is in parentheses. "
        "This is the stored main line; another mate can also be a solve in the app.</p>",
    ]
    for sec in sections:
        parts.append(f"<h2>{sec.index} · {esc(sec.label)}</h2>")
        parts.extend(solution_row(item) for item in sec.exercises)
    parts.append("</article>")
    return "".join(parts)


def render_html(
    sections: list[TrackSection],
    theme_name: str = "classic",
    pieces: str = "cburnett",
) -> str:
    total = sum(len(sec.exercises) for sec in sections)
    lo = min(sec.min_rating for sec in sections)
    hi = max(sec.max_rating for sec in sections)
    body = [
        "<article class='front'>",
        "<p class='series'>Chess Tactics Player</p>",
        "<h1>Phase 2<br>Thematic Practice</h1>",
        f"<p class='tagline'>{total:,} rated puzzles across {len(sections)} thematic ladders ({lo}–{hi}).</p>",
        "<h2>How to use this book</h2>",
        "<p>Each chapter focuses on a single tactical motif, climbing in rating from easier "
        "patterns to 2300+ (with Clearance / Interference spanning 1500–2446). Tracks with "
        "multiple sub-motifs show the specific sub-theme above each diagram.</p>",
        "<p>An open white dot means White to move; a filled black dot means Black. "
        "Cover the solutions while calculating—every position is verified for a clear winning "
        "or saving line.</p>",
        "<p>In the solutions at the back, move 1 is always the side to move and each puzzle’s "
        "rating appears in parentheses beside the line.</p>",
        _contents(sections),
        "</article>",
    ]
    body.extend(_track_sheets(sec, len(sections), theme_name=theme_name, pieces=pieces) for sec in sections)
    body.append(_solutions_html(sections))
    return wrap_document(
        "Phase 2 · Thematic Practice",
        "Phase 2 · Thematic Practice",
        "".join(body),
        theme_name=theme_name,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--theme", choices=tuple(THEMES), default="classic", help="Visual theme (default: classic).")
    parser.add_argument("--pieces", choices=PIECES_CHOICES, default="cburnett", help="Piece set (default: cburnett).")
    parser.add_argument("--out", type=Path, help="Explicit PDF output path.")
    parser.add_argument("--keep-html", action="store_true", help="Also write the print HTML next to the PDF.")
    parser.add_argument("--sample", action="store_true", help="Print one 3×3 worksheet with space for handwritten solutions.")
    args = parser.parse_args()
    self_check()
    sections = build_tracks()
    if args.sample:
        track = sections[0]
        exercises = track.exercises[:9]
        title = "Phase 2 · Thematic Practice"
        sheet = sheet_html(
            title, track.label, f"Exercises {span_text(exercises)}", exercises,
            theme_name=args.theme, pieces=args.pieces,
        )
        document = wrap_document(title, title, sheet, theme_name=args.theme)
        target = args.out or default_themed_path(ROOT / "books" / "_preview" / "phase2-worksheet.pdf", args.theme)
        out, pages, _ = write_and_print(document, target, args.keep_html, "phase2-worksheet.html")
        if pages != 1:
            raise SystemExit(f"Expected a one-page worksheet, got {pages} pages.")
        print(f"Wrote {out} ({pages} page, {len(exercises)} exercises).")
        return
    document = render_html(sections, theme_name=args.theme, pieces=args.pieces)
    target = args.out or default_themed_path(ROOT / "books" / "phase2-practice.pdf", args.theme)
    out, pages, kept = write_and_print(document, target, args.keep_html, "phase2-practice.html")
    total = sum(len(sec.exercises) for sec in sections)
    print(
        f"Wrote {out} ({out.stat().st_size // 1024} KB, {pages} pages, {args.theme}/{args.pieces}): "
        f"{len(sections)} tracks, {total} exercises."
    )
    if kept:
        print(f"HTML kept at {kept}")


if __name__ == "__main__":
    main()
