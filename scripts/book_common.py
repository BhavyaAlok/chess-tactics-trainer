"""Shared board SVG, CSS, piece themes, solution formatting, and headless PDF print helpers."""
from __future__ import annotations

import functools
import html
import os
import re
import shutil
import subprocess
import tempfile
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path

import chess
import chess.svg

from tactics.config import ROOT

STAUNTY_SVG_PATH = ROOT / "app" / "static" / "vendor" / "cm-chessboard" / "assets" / "pieces" / "staunty.svg"
_PIECE_ID_MAP = {
    "wk": "white-king",
    "wq": "white-queen",
    "wb": "white-bishop",
    "wn": "white-knight",
    "wr": "white-rook",
    "wp": "white-pawn",
    "bk": "black-king",
    "bq": "black-queen",
    "bb": "black-bishop",
    "bn": "black-knight",
    "br": "black-rook",
    "bp": "black-pawn",
}
_PIECE_DEF_RE = re.compile(r'<g id="((?:white|black)-[a-z]+)"[^>]*>.*?</g>', re.DOTALL)
_CHECK_GRAD_RE = re.compile(r'<radialGradient id="check_gradient"[^>]*>.*?</radialGradient>', re.DOTALL)

KIND_RANK = {"success": 0, "danger": 1, "info": 2}
_ID_RE = re.compile(r"""\bid=["']([^"']+)["']""")


@dataclass(frozen=True)
class BookTheme:
    name: str
    board_colors: dict[str, str]
    borders: bool
    arrow_colors: dict[str, str]
    fill_colors: dict[str, str]
    monochrome: bool


THEMES: dict[str, BookTheme] = {
    "classic": BookTheme(
        name="classic",
        board_colors={
            "square light": "#f4e7d1",
            "square dark": "#c4a574",
            "margin": "#ffffff",
            "coord": "#5c4a32",
            "inner border": "#6b5840",
            "outer border": "#6b5840",
        },
        borders=False,
        arrow_colors={"success": "#1b7f3a", "danger": "#b03a2e", "info": "#1a5276"},
        fill_colors={"framePrimary": "#d9ead3", "frameDanger": "#f5c6c2", "frameInfo": "#cfe2f3"},
        monochrome=False,
    ),
    "newspaper": BookTheme(
        name="newspaper",
        board_colors={
            "square light": "#ffffff",
            "square dark": "#d6d6d6",
            "margin": "#ffffff",
            "coord": "#111111",
            "inner border": "#111111",
            "outer border": "#ffffff",
        },
        borders=True,
        arrow_colors={"success": "#111111", "danger": "#666666", "info": "#333333"},
        fill_colors={"framePrimary": "#e4e4e4", "frameDanger": "#cccccc", "frameInfo": "#eeeeee"},
        monochrome=True,
    ),
}

PIECES_CHOICES = ("cburnett", "staunty")


@dataclass
class Exercise:
    number: int
    fen: str
    san: str
    kind: str
    puzzle_id: str
    rating: int
    tag: str = ""


def san_line(fen: str, uci_moves: list[str]) -> str:
    """Number the solver's moves from 1, whichever colour is to move.

    Opponent replies sit between those numbers, matching the lesson captions
    (``1. Nd4+ Kc4 2. Nxc2`` even when Black is to move).
    """
    board = chess.Board(fen)
    solver = board.turn
    parts: list[str] = []
    number = 1
    for uci in uci_moves:
        move = chess.Move.from_uci(uci)
        if move not in board.legal_moves:
            raise ValueError(f"illegal {uci} in {fen}")
        san = board.san(move)
        if board.turn == solver:
            parts.append(f"{number}. {san}")
            number += 1
        else:
            parts.append(san)
        board.push(move)
    return " ".join(parts)


def self_check() -> None:
    white = "2k1r3/8/4p3/3br3/8/7P/3Q1PPK/8 w - - 1 45"
    black = "8/8/5k2/1K3n1p/8/8/2B2P2/8 b - - 0 49"
    assert san_line(white, ["d2c3", "c8d8", "c3e5"]) == "1. Qc3+ Kd8 2. Qxe5"
    assert san_line(black, ["f5d4", "b5c4", "d4c2"]) == "1. Nd4+ Kc4 2. Nxc2"


def puzzle_line(puzzle: dict) -> str:
    """Solution from the position the solver sees (after the setup ply)."""
    return san_line(puzzle["start_fen"], list(puzzle["moves"][1:]))


@functools.lru_cache(maxsize=2)
def _staunty_defs(monochrome: bool) -> dict[str, str]:
    """Load vendored Staunty piece SVG groups scaled from 40x40 to python-chess's 45x45 square."""
    raw = STAUNTY_SVG_PATH.read_text(encoding="utf-8")
    root = ET.fromstring(raw)
    ns = "{http://www.w3.org/2000/svg}"

    def _strip_ns_and_ids(elem: ET.Element) -> None:
        if elem.tag.startswith(ns):
            elem.tag = elem.tag[len(ns) :]
        elem.attrib.pop("id", None)
        if monochrome:
            if elem.attrib.get("fill") == "#5f5955":
                elem.attrib["fill"] = "#262626"
            elif elem.attrib.get("fill") == "#f0f0f0":
                elem.attrib["fill"] = "#ffffff"
            if elem.attrib.get("stroke") == "#1e1e1e":
                elem.attrib["stroke"] = "#111111"
        for child in elem:
            _strip_ns_and_ids(child)

    out: dict[str, str] = {}
    for elem in root:
        tag = elem.tag[len(ns) :] if elem.tag.startswith(ns) else elem.tag
        if tag != "g":
            continue
        short_id = elem.attrib.get("id", "")
        target_id = _PIECE_ID_MAP.get(short_id)
        if not target_id:
            continue
        _strip_ns_and_ids(elem)
        inner_transform = elem.attrib.get("transform", "")
        children_xml = "".join(ET.tostring(child, encoding="unicode") for child in elem)
        inner_group = f'<g transform="{inner_transform}">{children_xml}</g>' if inner_transform else children_xml
        out[target_id] = f'<g id="{target_id}" transform="scale(1.125)">{inner_group}</g>'
    return out


def _arrows(raw: list[dict], theme: BookTheme) -> list[chess.svg.Arrow]:
    best: dict[tuple[str, str], str] = {}
    for arrow in raw or []:
        key = (arrow["from"], arrow["to"])
        kind = arrow.get("kind") or "info"
        previous = best.get(key)
        if previous is None or KIND_RANK.get(kind, 9) < KIND_RANK.get(previous, 9):
            best[key] = kind
    return [
        chess.svg.Arrow(
            chess.parse_square(src),
            chess.parse_square(dst),
            color=theme.arrow_colors.get(kind, "#555555"),
        )
        for (src, dst), kind in best.items()
    ]


def _fills(raw: list[dict], theme: BookTheme) -> dict[int, str]:
    fill: dict[int, str] = {}
    for marker in raw or []:
        fill[chess.parse_square(marker["sq"])] = theme.fill_colors.get(marker.get("kind"), "#e8e8e8")
    return fill


def render_board(
    fen: str,
    arrows: list[dict] | None = None,
    markers: list[dict] | None = None,
    theme_name: str = "classic",
    pieces: str = "cburnett",
) -> str:
    theme = THEMES[theme_name]
    board = chess.Board(fen)
    check = board.king(board.turn) if board.is_check() else None
    svg = chess.svg.board(
        board,
        orientation=board.turn,
        arrows=_arrows(arrows or [], theme),
        fill=_fills(markers or [], theme),
        check=check,
        coordinates=True,
        borders=theme.borders,
        colors=theme.board_colors,
    )
    if theme.borders:
        # Remove the outer margin stroke so nothing touches the viewBox edge,
        # and make the 8x8 inner board border crisp on all four sides.
        svg = svg.replace(
            '<rect x="0.5" y="0.5" width="393" height="393" fill="none" stroke="#ffffff" stroke-width="1" />',
            "",
        )
        svg = svg.replace(
            'x="16.5" y="16.5" width="361" height="361" fill="none" stroke="#111111" stroke-width="1"',
            'x="16" y="16" width="362" height="362" fill="none" stroke="#111111" stroke-width="1.6"',
        )
    if pieces == "staunty":
        piece_map = _staunty_defs(theme.monochrome)
        svg = _PIECE_DEF_RE.sub(lambda m: piece_map.get(m.group(1), m.group(0)), svg)
    if theme.monochrome and "check_gradient" in svg:
        svg = _CHECK_GRAD_RE.sub(
            '<radialGradient id="check_gradient" r="0.5">'
            '<stop offset="0%" stop-color="#666666" stop-opacity="0.85" />'
            '<stop offset="55%" stop-color="#888888" stop-opacity="0.7" />'
            '<stop offset="100%" stop-color="#bbbbbb" stop-opacity="0.0" />'
            "</radialGradient>",
            svg,
        )
    return svg


def uniquify_svg(svg: str, prefix: str) -> str:
    idents = sorted(set(_ID_RE.findall(svg)), key=len, reverse=True)
    for ident in idents:
        token = f"{prefix}{ident}"
        svg = svg.replace(f'id="{ident}"', f'id="{token}"')
        svg = svg.replace(f"id='{ident}'", f"id='{token}'")
        svg = svg.replace(f"url(#{ident})", f"url(#{token})")
        svg = svg.replace(f'href="#{ident}"', f'href="#{token}"')
        svg = svg.replace(f"href='#{ident}'", f"href='#{token}'")
    return svg


def esc(text: object) -> str:
    return html.escape(str(text), quote=True)


def side_class(fen: str) -> str:
    return "w" if chess.Board(fen).turn == chess.WHITE else "b"


def side_name(fen: str) -> str:
    return "White to move" if chess.Board(fen).turn == chess.WHITE else "Black to move"


def board_html(
    fen: str,
    prefix: str,
    arrows: list[dict] | None = None,
    markers: list[dict] | None = None,
    theme_name: str = "classic",
    pieces: str = "cburnett",
) -> str:
    svg = uniquify_svg(
        render_board(fen, arrows=arrows, markers=markers, theme_name=theme_name, pieces=pieces),
        prefix,
    )
    return f'<div class="board">{svg}</div>'


def exercise_cell(
    exercise: Exercise,
    label: str = "",
    theme_name: str = "classic",
    pieces: str = "cburnett",
) -> str:
    tag_text = label if label else exercise.tag
    kind_html = f'<span class="kind">{esc(tag_text)}</span>' if tag_text else ""
    return (
        f'<div class="cell">'
        f'<div class="num"><span>{exercise.number}</span>{kind_html}</div>'
        f'{board_html(exercise.fen, f"e{exercise.number}-", theme_name=theme_name, pieces=pieces)}'
        f'<div class="stm stm-{side_class(exercise.fen)}">{esc(side_name(exercise.fen))}</div>'
        '<div class="solution-lines" aria-hidden="true"><div></div><div></div></div>'
        f"</div>"
    )


def sheet_html(
    kicker: str,
    title: str,
    detail: str,
    exercises: list[Exercise],
    label: str = "",
    theme_name: str = "classic",
    pieces: str = "cburnett",
) -> str:
    cells = "".join(
        exercise_cell(ex, label=label, theme_name=theme_name, pieces=pieces)
        for ex in exercises
    )
    return (
        '<section class="sheet">'
        f'<p class="kicker">{esc(kicker)}</p>'
        f"<h2>{esc(title)}</h2>"
        f'<p class="detail">{esc(detail)}</p>'
        f'<div class="grid">{cells}</div>'
        f"</section>"
    )


def chunks(items: list[Exercise], size: int) -> list[list[Exercise]]:
    return [items[offset : offset + size] for offset in range(0, len(items), size)]


def span_text(exercises: list[Exercise]) -> str:
    if not exercises:
        return ""
    if len(exercises) == 1:
        return str(exercises[0].number)
    return f"{exercises[0].number}–{exercises[-1].number}"


def solution_row(item: Exercise) -> str:
    who = "W" if side_class(item.fen) == "w" else "B"
    return (
        f'<p class="sol">'
        f'<span class="n">{item.number}</span>'
        f'<span class="who">{who}</span>'
        f'<span class="line">{esc(item.san)} <span class="rat">({item.rating})</span></span>'
        f"</p>"
    )


_NEWSPAPER_CSS = """
body {
  font-family: Georgia, "Times New Roman", serif;
  color: #111111;
}
.kicker, .series, .kind, .who, table.contents th, .back h3 {
  color: #111111;
}
.series {
  border-bottom: 1.5pt solid #111111;
  padding-bottom: 2mm;
  margin-bottom: 6mm;
  font-family: "Helvetica Neue", Arial, sans-serif;
  font-weight: 700;
}
.kicker {
  font-family: "Helvetica Neue", Arial, sans-serif;
  font-weight: 700;
  color: #444444;
}
.tagline { color: #222222; }
.detail, .stm, .rat, .concept .caption, .set-banner .set-meta { color: #333333; }
.stm::before { border-color: #111111; }
.stm-w::before { background: #ffffff; }
.stm-b::before { background: #111111; }
.num, .kind { font-family: "Helvetica Neue", Arial, sans-serif; }
.kind { color: #333333; }
.set-banner { border-bottom-color: #111111; }
.concept { border-top-color: #999999; }
table.contents th { border-bottom: 1pt solid #111111; }
table.contents td { border-bottom-color: #cccccc; }
.sheet h2, .flow-sheet h2 {
  border-bottom: 0.8pt solid #111111;
  padding-bottom: 1.5mm;
  margin-bottom: 1.5mm;
}
"""


def book_css(running_title: str, theme_name: str = "classic", extra_css: str = "") -> str:
    safe_title = running_title.replace('"', '\\"')
    page_muted = "#444444" if theme_name == "newspaper" else "#7a6a58"
    page_font = 'Georgia, "Times New Roman", serif' if theme_name == "newspaper" else '"Palatino Linotype", Palatino, Georgia, serif'
    theme_override = _NEWSPAPER_CSS if theme_name == "newspaper" else ""
    return f"""@page {{
  size: A4;
  margin: 13mm 12mm 14mm;
  @bottom-center {{
    content: counter(page);
    font-family: {page_font};
    font-size: 9pt;
    color: {page_muted};
  }}
  @bottom-right {{
    content: "{safe_title}";
    font-family: {page_font};
    font-size: 8pt;
    color: {page_muted};
  }}
}}
@page :first {{
  @bottom-center {{ content: none; }}
  @bottom-right {{ content: none; }}
}}
* {{ box-sizing: border-box; -webkit-print-color-adjust: exact; print-color-adjust: exact; }}
html, body {{ margin: 0; padding: 0; }}
body {{
  font-family: "Palatino Linotype", Palatino, Georgia, serif;
  color: #2c2416;
  font-size: 11pt;
  line-height: 1.4;
}}
h1 {{ font-weight: 600; font-size: 22pt; line-height: 1.15; margin: 0 0 3mm; }}
h2 {{ font-weight: 600; font-size: 14pt; margin: 0 0 1mm; }}
h3 {{ font-weight: 600; font-size: 12pt; margin: 0 0 1.5mm; }}
p {{ margin: 0 0 2.5mm; }}
.kicker {{
  margin: 0 0 1mm;
  font-size: 8.5pt;
  letter-spacing: 0.12em;
  text-transform: uppercase;
  color: #8a6a3b;
}}
.series {{
  letter-spacing: 0.16em;
  text-transform: uppercase;
  font-size: 9pt;
  color: #8a6a3b;
  margin-bottom: 8mm;
}}
.front h1 {{ font-size: 32pt; margin-bottom: 4mm; }}
.tagline {{ font-style: italic; color: #4a3f32; }}
.theory {{ margin-top: 2mm; }}
.front h2 {{ margin-top: 6mm; }}
.board svg {{ width: 100%; height: auto; display: block; }}
.chapter {{ break-before: page; }}
.sheet {{ break-before: page; }}
.sheet h2 {{ font-size: 13pt; }}
.detail {{ font-size: 9.5pt; color: #5c4a32; margin-bottom: 4mm; }}
.grid {{
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 4mm 7mm;
}}
.cell {{ break-inside: avoid; text-align: center; width: 54mm; justify-self: center; }}
.solution-lines {{ margin: 0 1mm; }}
.solution-lines > div {{ height: 6mm; border-bottom: 0.75pt dotted #555; }}
.num {{
  display: flex;
  min-height: 5mm;
  justify-content: space-between;
  align-items: baseline;
  gap: 2mm;
  font-variant-numeric: tabular-nums;
  font-weight: 700;
  font-size: 10pt;
  text-align: left;
  margin: 0 1mm 0.8mm;
}}
.kind {{
  font-weight: 500;
  font-size: 7pt;
  letter-spacing: 0.04em;
  text-transform: uppercase;
  color: #8a6a3b;
  text-align: right;
  line-height: 1.15;
}}
.stm {{ font-size: 8pt; color: #5c4a32; margin-top: 0.8mm; text-align: left; margin-left: 1mm; }}
.stm::before {{
  content: "";
  display: inline-block;
  width: 6.5px;
  height: 6.5px;
  border-radius: 50%;
  margin-right: 4px;
  vertical-align: 0;
  border: 1.1px solid #2c2416;
}}
.stm-w::before {{ background: #fff; }}
.stm-b::before {{ background: #2c2416; }}
.set-banner {{
  grid-column: 1 / -1;
  break-after: avoid;
  display: flex;
  justify-content: space-between;
  align-items: baseline;
  padding: 2mm 0 1mm;
  margin-top: 1.5mm;
  border-bottom: 0.6pt solid #e4d8c4;
}}
.set-banner:first-child {{ margin-top: 0; }}
.set-banner .set-title {{ font-weight: 600; font-size: 11pt; }}
.set-banner .set-meta {{ font-size: 8.5pt; color: #5c4a32; font-variant-numeric: tabular-nums; }}
table.contents {{ width: 100%; border-collapse: collapse; margin-top: 4mm; font-size: 10.5pt; }}
table.contents th {{ text-align: left; font-weight: 600; font-size: 8.5pt; letter-spacing: 0.08em; text-transform: uppercase; color: #8a6a3b; padding-bottom: 1.5mm; border-bottom: 0.6pt solid #e4d8c4; }}
table.contents th.nums {{ text-align: right; }}
table.contents td {{ padding: 1.1mm 2mm 1.1mm 0; border-bottom: 0.3pt solid #f0e6d6; vertical-align: baseline; }}
table.contents .nums {{ text-align: right; font-variant-numeric: tabular-nums; width: 28mm; white-space: nowrap; }}
.back {{ break-before: page; columns: 2; column-gap: 8mm; }}
.back h1, .back .lead, .back h2 {{ column-span: all; }}
.back h2 {{ margin-top: 4mm; font-size: 12.5pt; break-after: avoid; }}
.back h2.sol-break {{ break-before: page; margin-top: 0; }}
.sol {{
  display: grid;
  grid-template-columns: 8.5mm 3.5mm 1fr;
  column-gap: 1.2mm;
  align-items: baseline;
  break-inside: avoid;
  font-size: 9.5pt;
  line-height: 1.35;
  margin: 0 0 1mm;
  font-variant-numeric: tabular-nums;
}}
.n {{ font-weight: 700; }}
.who {{ color: #8a6a3b; font-size: 8pt; }}
.rat {{ color: #7a6a58; font-size: 8.5pt; margin-left: 0.8mm; white-space: nowrap; }}
@media screen {{
  body {{ background: #e7e1d6; }}
  .front, .chapter, .sheet, .back {{
    background: white;
    width: 210mm;
    min-height: 297mm;
    margin: 8mm auto;
    padding: 13mm 12mm 14mm;
    box-shadow: 0 1px 6px rgba(0,0,0,.12);
  }}
}}
{theme_override}
{extra_css}"""


def wrap_document(
    title: str,
    running_title: str,
    body_html: str,
    theme_name: str = "classic",
    extra_css: str = "",
) -> str:
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>{esc(title)}</title>
<style>
{book_css(running_title, theme_name=theme_name, extra_css=extra_css)}
</style>
</head>
<body>
{body_html}
</body>
</html>
"""


def default_themed_path(base_path: Path, theme_name: str) -> Path:
    if theme_name == "classic":
        return base_path
    return base_path.with_stem(f"{base_path.stem}-{theme_name}")


def find_browser() -> Path:
    override = os.environ.get("CTART_PDF_BROWSER")
    if override:
        path = Path(override)
        if path.is_file():
            return path
        raise SystemExit(f"CTART_PDF_BROWSER is not a file: {path}")
    roots = [
        os.environ.get("PROGRAMFILES(X86)", ""),
        os.environ.get("PROGRAMFILES", ""),
        os.environ.get("LOCALAPPDATA", ""),
    ]
    relatives = [
        Path("Microsoft/Edge/Application/msedge.exe"),
        Path("Google/Chrome/Application/chrome.exe"),
    ]
    for root in roots:
        if not root:
            continue
        for relative in relatives:
            candidate = Path(root) / relative
            if candidate.is_file():
                return candidate
    found = shutil.which("msedge") or shutil.which("chrome")
    if found:
        return Path(found)
    raise SystemExit("Edge or Chrome is required to print the PDF. Set CTART_PDF_BROWSER to the browser executable.")


def print_pdf(html_path: Path, pdf_path: Path) -> None:
    browser = find_browser()
    pdf_path.parent.mkdir(parents=True, exist_ok=True)
    if pdf_path.exists():
        pdf_path.unlink()
    command = [
        str(browser),
        "--headless=new",
        "--disable-gpu",
        "--no-first-run",
        "--no-default-browser-check",
        "--no-pdf-header-footer",
        f"--print-to-pdf={pdf_path}",
        html_path.resolve().as_uri(),
    ]
    completed = subprocess.run(command, capture_output=True, text=True, timeout=300, check=False)
    if completed.returncode != 0 or not pdf_path.is_file() or pdf_path.stat().st_size < 10_000:
        detail = (completed.stderr or completed.stdout or "").strip()
        raise SystemExit(f"PDF print failed ({completed.returncode}). {detail[:800]}")


def pdf_page_count(path: Path) -> int:
    data = path.read_bytes()
    return len(re.findall(rb"/Type\s*/Page(?!s)", data))


def write_and_print(document: str, out_path: Path, keep_html: bool, temp_name: str) -> tuple[Path, int, Path | None]:
    out = out_path.resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    if keep_html:
        html_path = out.with_suffix(".html")
        html_path.write_text(document, encoding="utf-8")
        print_pdf(html_path, out)
        kept: Path | None = html_path
    else:
        with tempfile.TemporaryDirectory(prefix="ctp-book-") as tmp:
            html_path = Path(tmp) / temp_name
            html_path.write_text(document, encoding="utf-8")
            print_pdf(html_path, out)
        kept = None
    return out, pdf_page_count(out), kept
