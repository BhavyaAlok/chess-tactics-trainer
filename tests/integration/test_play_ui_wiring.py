"""Static checks that the play page's turn bar and Next button stay wired together.

There is no browser in the test suite, so these guard the markup, the script and
the stylesheet against drifting apart.
"""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PLAY_JS = (ROOT / "app/static/js/play.js").read_text(encoding="utf-8")
BASE_CSS = (ROOT / "app/static/css/base.css").read_text(encoding="utf-8")


def _function_body(source: str, name: str) -> str:
    start = source.index(f"function {name}(")
    return source[start : source.index("\n}\n", start)]


def test_turn_bar_markup_has_label_and_next_button(shared_client):
    html = shared_client.get("/play?pack=p2").text
    bar = re.search(r'<div class="turn-banner turn-bar" id="turn-bar">(.*?)</div>', html, re.S)
    assert bar, "play page lost its turn bar"
    assert 'id="turn-badge"' in bar.group(1)
    button = re.search(r'<button[^>]*id="turn-next-btn"[^>]*>', bar.group(1))
    assert button and " hidden" in button.group(0), "Next starts hidden"
    assert 'id="next-btn"' in html, "the panel Next button is kept for desktop"


def test_next_is_shown_on_the_bar_whenever_it_is_shown_in_the_panel():
    show = _function_body(PLAY_JS, "showNext")
    assert "el.next.hidden = false" in show and "el.turnNext.hidden = false" in show


def test_next_is_hidden_again_for_each_new_puzzle_and_clicking_it_advances():
    load = _function_body(PLAY_JS, "loadPuzzle")
    assert "el.turnNext.hidden = true" in load
    assert 'el.turnNext.addEventListener("click", nextPuzzle)' in PLAY_JS


def test_turn_bar_colours_follow_the_side_to_move():
    orient = _function_body(PLAY_JS, "setOrientation")
    assert 'toggle("turn-w", white)' in orient and 'toggle("turn-b", !white)' in orient
    for selector in (".turn-banner.turn-w", ".turn-banner.turn-b", ".turn-bar .turn-label"):
        assert selector in BASE_CSS, selector


def test_label_is_centred_with_room_for_the_button():
    assert re.search(r"\.turn-bar\s*\{[^}]*grid-template-columns:\s*1fr auto 1fr", BASE_CSS)
    assert re.search(r"\.turn-banner\s*\{[^}]*justify-content:\s*center", BASE_CSS)
