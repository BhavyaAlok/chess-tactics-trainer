"""Build the Phase 1 learning book: lessons with examples, tagged & untagged practice, solutions at the back.

Writes an A4 PDF. Board diagrams come from python-chess; Edge or Chrome prints the HTML.

    python -m scripts.build_phase1_book
    python -m scripts.build_phase1_book --theme newspaper --keep-html
    python -m scripts.build_phase1_book --out books/phase1-learning.pdf --keep-html
"""
from __future__ import annotations

import argparse
import json
from dataclasses import dataclass, field
from pathlib import Path

from scripts.book_common import (
    PIECES_CHOICES,
    THEMES,
    Exercise,
    board_html,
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
from tactics.config import PART1_TRACKS, PHASE1_CHAPTERS_DIR, PHASE1_LEARN_FILE, PHASE1_PACK_FILES, ROOT

TAG_LABELS = {
    "deflection": "Deflection / Attraction",
}
TRACK_LABELS = {track.key: TAG_LABELS.get(track.key, track.label) for track in PART1_TRACKS}

PHASE1_CSS = """
.look { margin: 2mm 0 4mm 5mm; padding: 0; }
.look li { margin: 0 0 1mm; }
.concept {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 68mm;
  column-gap: 6mm;
  margin: 5mm 0 2mm;
  padding-top: 3mm;
  border-top: 0.4pt solid #e4d8c4;
  break-inside: avoid;
}
.concept-copy, .concept .caption { overflow-wrap: anywhere; }
.concept .board { grid-column: 2; grid-row: 1; }
.concept .caption {
  grid-column: 1 / -1;
  margin: 2mm 0 0;
  font-size: 9pt;
  font-style: italic;
  color: #5c4a32;
}
.concept ul { margin: 1mm 0 0 4.5mm; padding: 0; }
.concept li { margin: 0 0 1mm; }
"""


@dataclass
class Concept:
    title: str
    summary: str
    bullets: list[str]
    fen: str
    caption: str
    arrows: list[dict]
    markers: list[dict]


@dataclass
class Chapter:
    index: int
    key: str
    title: str
    tagline: str
    theory: str
    checklist: list[str]
    concepts: list[Concept]
    exercises: list[Exercise] = field(default_factory=list)


def _load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def build_chapters() -> tuple[list[Chapter], list[Exercise], list[Exercise]]:
    learn = _load(PHASE1_LEARN_FILE)
    tagged_puzzles = _load(PHASE1_PACK_FILES["p1_tagged"])["puzzles"]
    mixed_puzzles = _load(PHASE1_PACK_FILES["p1_mixed"])["puzzles"]
    examples_by_track = {chapter["track"]: chapter.get("examples", []) for chapter in learn["chapters"]}

    chapters: list[Chapter] = []
    number = 1
    for index, track in enumerate(PART1_TRACKS, start=1):
        lesson_path = PHASE1_CHAPTERS_DIR / track.key / "lesson.json"
        lesson = _load(lesson_path) if lesson_path.is_file() else {}
        concepts = [
            Concept(
                title=item.get("title") or "Concept",
                summary=item.get("summary") or "",
                bullets=list(item.get("bullets") or []),
                fen=item["fen"],
                caption=item.get("caption") or "",
                arrows=list(item.get("arrows") or []),
                markers=list(item.get("markers") or []),
            )
            for item in lesson.get("concepts") or []
        ]
        exercises: list[Exercise] = []
        examples = sorted(examples_by_track.get(track.key, []), key=lambda item: item.get("example_index", 0))
        for example in examples:
            exercises.append(
                Exercise(
                    number=number,
                    fen=example["start_fen"],
                    san=puzzle_line(example),
                    kind="example",
                    puzzle_id=example["id"],
                    rating=int(example["rating"]),
                    tag="Example",
                )
            )
            number += 1
        chapters.append(
            Chapter(
                index=index,
                key=track.key,
                title=lesson.get("title") or track.label,
                tagline=lesson.get("tagline") or "",
                theory=lesson.get("basic_theory") or "",
                checklist=list(lesson.get("checklist") or []),
                concepts=concepts,
                exercises=exercises,
            )
        )

    tagged: list[Exercise] = []
    drills = sorted(
        tagged_puzzles,
        key=lambda puzzle: (puzzle.get("ladder_index", 0), puzzle.get("rating", 0)),
    )
    for puzzle in drills:
        track_key = puzzle.get("track") or ""
        tagged.append(
            Exercise(
                number=number,
                fen=puzzle["start_fen"],
                san=puzzle_line(puzzle),
                kind="practice",
                puzzle_id=puzzle["id"],
                rating=int(puzzle["rating"]),
                tag=TRACK_LABELS.get(track_key, track_key),
            )
        )
        number += 1

    mixed: list[Exercise] = []
    for puzzle in sorted(mixed_puzzles, key=lambda item: item.get("deck_index", 0)):
        mixed.append(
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
    return chapters, tagged, mixed


def _chapter_html(chapter: Chapter, theme_name: str, pieces: str) -> str:
    checklist = "".join(f"<li>{esc(item)}</li>" for item in chapter.checklist)
    checklist_html = f"<ol class='look'>{checklist}</ol>" if checklist else ""
    concepts: list[str] = []
    for offset, concept in enumerate(chapter.concepts, start=1):
        bullets = "".join(f"<li>{esc(item)}</li>" for item in concept.bullets)
        bullets_html = f"<ul>{bullets}</ul>" if bullets else ""
        summary = f"<p>{esc(concept.summary)}</p>" if concept.summary else ""
        caption = f'<p class="caption">{esc(concept.caption)}</p>' if concept.caption else ""
        concepts.append(
            "<section class='concept'>"
            "<div class='concept-copy'>"
            f"<h3>{esc(concept.title)}</h3>"
            f"{summary}{bullets_html}"
            "</div>"
            f"{board_html(concept.fen, f'c{chapter.index}-{offset}-', concept.arrows, concept.markers, theme_name=theme_name, pieces=pieces)}"
            f"{caption}"
            "</section>"
        )
    tagline = f'<p class="tagline">{esc(chapter.tagline)}</p>' if chapter.tagline else ""
    theory = f'<p class="theory">{esc(chapter.theory)}</p>' if chapter.theory else ""
    study = (
        f'<article class="chapter">'
        f'<p class="kicker">Phase 1 · Motif {chapter.index} of {len(PART1_TRACKS)}</p>'
        f"<h1>{chapter.index} · {esc(chapter.title)}</h1>"
        f"{tagline}{theory}"
        f"{checklist_html}"
        f"{''.join(concepts)}"
        f"</article>"
    )
    sheets: list[str] = []
    groups = chunks(chapter.exercises, 9)
    for group_index, group in enumerate(groups, start=1):
        page = f" · sheet {group_index}" if len(groups) > 1 else ""
        sheets.append(
            sheet_html(
                f"Phase 1.1 · {chapter.title}",
                f"{chapter.index} · {chapter.title}",
                f"Examples {span_text(group)}{page}",
                group,
                theme_name=theme_name,
                pieces=pieces,
            )
        )
    return study + "".join(sheets)


def _tagged_html(tagged: list[Exercise], theme_name: str, pieces: str) -> str:
    sheets = []
    groups = chunks(tagged, 9)
    for group_index, group in enumerate(groups, start=1):
        sheets.append(
            sheet_html(
                "Phase 1.2 · motifs shown",
                "Tagged practice",
                f"{span_text(group)} · {group_index} of {len(groups)}",
                group,
                theme_name=theme_name,
                pieces=pieces,
            )
        )
    min_r = min(item.rating for item in tagged)
    max_r = max(item.rating for item in tagged)
    intro = (
        '<article class="chapter">'
        '<p class="kicker">Phase 1.2</p>'
        "<h1>Tagged practice</h1>"
        f"<p class='tagline'>{len(tagged)} positions across all {len(PART1_TRACKS)} motifs, "
        f"ordered from {min_r} to {max_r}.</p>"
        "<p class='theory'>Each diagram names its motif and climbs gradually in difficulty. "
        "Use these positions to test pattern recognition across motifs before moving on to the "
        "untagged section. Ratings are listed with the solutions at the back.</p>"
        "</article>"
    )
    return intro + "".join(sheets)


def _mixed_html(mixed: list[Exercise], theme_name: str, pieces: str) -> str:
    sheets = []
    groups = chunks(mixed, 9)
    for group_index, group in enumerate(groups, start=1):
        sheets.append(
            sheet_html(
                "Phase 1.3 · motifs hidden",
                "Untagged practice",
                f"{span_text(group)} · {group_index} of {len(groups)}",
                group,
                theme_name=theme_name,
                pieces=pieces,
            )
        )
    intro = (
        '<article class="chapter">'
        '<p class="kicker">Phase 1.3</p>'
        "<h1>Untagged practice</h1>"
        "<p class='tagline'>One hundred positions, shuffled across every motif.</p>"
        "<p class='theory'>The diagram pages that follow do not name the theme. "
        "Treat each one as a fresh position: find the forcing move, then the rest of the line. "
        "Ratings are not shown on the diagrams; you can check them in the solutions at the back.</p>"
        "</article>"
    )
    return intro + "".join(sheets)


def _solutions_html(chapters: list[Chapter], tagged: list[Exercise], mixed: list[Exercise]) -> str:
    parts = [
        '<article class="back">',
        "<h1>Solutions</h1>",
        "<p class='lead'>Move 1 is the side to move on the diagram. "
        "The moves in between are the opponent’s replies, and each problem’s rating is in parentheses. "
        "This is the stored main line; another mate can also be a solve in the app.</p>",
    ]
    for chapter in chapters:
        parts.append(f"<h2>{chapter.index} · {esc(chapter.title)}</h2>")
        parts.extend(solution_row(item) for item in chapter.exercises)
    parts.append("<h2>Tagged practice</h2>")
    parts.extend(solution_row(item) for item in tagged)
    parts.append('<h2 class="sol-break">Untagged practice</h2>')
    parts.extend(solution_row(item) for item in mixed)
    parts.append("</article>")
    return "".join(parts)


def _contents(chapters: list[Chapter], tagged: list[Exercise], mixed: list[Exercise]) -> str:
    rows = []
    for chapter in chapters:
        rows.append(
            f"<tr><td>{chapter.index}</td><td>{esc(chapter.title)}</td>"
            f"<td class='nums'>{esc(span_text(chapter.exercises))}</td></tr>"
        )
    rows.append(
        f"<tr><td>1.2</td><td>Tagged practice</td><td class='nums'>{esc(span_text(tagged))}</td></tr>"
    )
    rows.append(
        f"<tr><td>1.3</td><td>Untagged practice</td><td class='nums'>{esc(span_text(mixed))}</td></tr>"
    )
    return (
        "<table class='contents'>"
        "<thead><tr><th></th><th>Section</th><th class='nums'>Exercises</th></tr></thead>"
        f"<tbody>{''.join(rows)}</tbody></table>"
    )


def render_html(
    chapters: list[Chapter],
    tagged: list[Exercise],
    mixed: list[Exercise],
    theme_name: str = "classic",
    pieces: str = "cburnett",
) -> str:
    exercise_count = sum(len(chapter.exercises) for chapter in chapters) + len(tagged) + len(mixed)
    arrow_note = (
        "Dark black arrows are the move to play. Lighter gray arrows are the threats that move creates."
        if theme_name == "newspaper"
        else "Green arrows are the move to play. Red arrows are the threats that move creates."
    )
    body = [
        "<article class='front'>",
        "<p class='series'>Chess Tactics Player</p>",
        "<h1>Phase 1<br>Learning</h1>",
        f"<p class='tagline'>{exercise_count} exercises across {len(chapters)} motifs. "
        "Annotated lessons with five examples per motif, then tagged practice, untagged practice, and rated solutions at the back.</p>",
        "<h2>How to use this book</h2>",
        f"<p>Each motif opens with the lesson: a short explanation, a checklist, and diagrams "
        f"that already show the idea. {arrow_note} Read those pages with the arrows visible.</p>",
        "<p>The sheet after each lesson holds five examples for that motif. After all 13 chapters "
        "come 50 tagged practice positions (ordered by rating with the motif named), then 100 untagged "
        "positions across every motif. An open white dot means White to move; a filled black dot means Black.</p>",
        "<p>In the solutions, move 1 is always the side to move and each puzzle’s rating is shown "
        "beside the line. Cover the line, find your own, then check. A wrong try in the app can be "
        "replayed; on paper, mark it and come back.</p>",
        _contents(chapters, tagged, mixed),
        "</article>",
    ]
    body.extend(_chapter_html(chapter, theme_name=theme_name, pieces=pieces) for chapter in chapters)
    body.append(_tagged_html(tagged, theme_name=theme_name, pieces=pieces))
    body.append(_mixed_html(mixed, theme_name=theme_name, pieces=pieces))
    body.append(_solutions_html(chapters, tagged, mixed))
    return wrap_document(
        "Phase 1 · Learning",
        "Phase 1 · Learning",
        "".join(body),
        theme_name=theme_name,
        extra_css=PHASE1_CSS,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--theme", choices=tuple(THEMES), default="classic", help="Visual theme (default: classic).")
    parser.add_argument("--pieces", choices=PIECES_CHOICES, default="cburnett", help="Piece set (default: cburnett).")
    parser.add_argument("--out", type=Path, help="Explicit PDF output path.")
    parser.add_argument("--keep-html", action="store_true", help="Also write the print HTML next to the PDF.")
    args = parser.parse_args()
    self_check()
    chapters, tagged, mixed = build_chapters()
    document = render_html(chapters, tagged, mixed, theme_name=args.theme, pieces=args.pieces)
    target = args.out or default_themed_path(ROOT / "books" / "phase1-learning.pdf", args.theme)
    out, pages, kept = write_and_print(document, target, args.keep_html, "phase1-learning.html")
    exercises = sum(len(chapter.exercises) for chapter in chapters) + len(tagged) + len(mixed)
    concepts = sum(len(chapter.concepts) for chapter in chapters)
    print(
        f"Wrote {out} ({out.stat().st_size // 1024} KB, {pages} pages, {args.theme}/{args.pieces}): "
        f"{len(chapters)} chapters, {concepts} concept diagrams, {exercises} exercises."
    )
    if kept:
        print(f"HTML kept at {kept}")


if __name__ == "__main__":
    main()
