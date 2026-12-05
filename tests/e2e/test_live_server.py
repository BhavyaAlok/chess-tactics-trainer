"""End-to-end: drive a real server over HTTP the way the browser would.

These tests cannot execute the page JavaScript, so instead they verify
everything the browser needs to do so: pages render with a board mount point,
every referenced asset and ES-module import resolves, decks contain puzzles,
and a puzzle can be played to completion and shows up in the progress pages.
"""
from __future__ import annotations

import json
import posixpath
import re

import chess
import pytest

pytestmark = pytest.mark.e2e

DECK_PACKS = ("p1", "p2", "p3", "pre", "p0_tagged", "p0_mixed")
PAGES = (
    "/",
    "/part1",
    "/prealignment",
    "/phase0",
    "/phase0/chapters",
    "/phase0/mate_in_1",
    "/play?pack=p1&track=mate_in_1",
    "/play?pack=p1&track=all",
    "/play?pack=p2",
    "/play?pack=p3",
    "/play?pack=pre&set=1",
    "/play?pack=p0_tagged",
    "/play?pack=p0_mixed",
    "/review",
    "/stats",
    "/analysis",
    "/settings",
    "/admin",
    "/admin/puzzles",
    "/admin/phase0",
)
ASSET_RE = re.compile(r"""(?:src|href)=["'](/static/[^"'?#]+)""")
IMPORTMAP_RE = re.compile(
    r'<script type="importmap">\s*(.*?)\s*</script>', re.DOTALL
)
IMPORT_RE = re.compile(r"""(?:from\s+|import\s*\(?\s*)["'](\.{1,2}/[^"']+)["']""")
MODULE_SRC_RE = re.compile(
    r"""<script type="module" src=["'](/static/[^"'?#]+)"""
)


def _first_solver_move_wrong(puzzle_id: str, http) -> str:
    """A legal move that is neither the stored answer nor an alternative mate."""
    puzzle = http.get(f"/api/puzzle/{puzzle_id}").json()["puzzle"]
    expected = http.get(
        "/api/solution", params={"puzzle_id": puzzle_id, "ply": 0}
    ).json()["moves"][0]["uci"]
    board = chess.Board(puzzle["start_fen"])
    for move in board.legal_moves:
        if move.uci() == expected:
            continue
        board.push(move)
        mates = board.is_checkmate()
        board.pop()
        if not mates:
            return move.uci()
    raise AssertionError("no wrong legal move available")


def _play_solution(http, puzzle_id: str, **stats) -> dict:
    """Play every solver move; return the final ``/api/attempt`` response."""
    moves = http.get(
        "/api/solution", params={"puzzle_id": puzzle_id, "ply": 0}
    ).json()["moves"]
    final: dict = {}
    for ply in range(0, len(moves), 2):
        response = http.post(
            "/api/attempt",
            json={
                "puzzle_id": puzzle_id,
                "uci": moves[ply]["uci"],
                "ply": ply,
                **stats,
            },
        )
        assert response.status_code == 200, response.text
        final = response.json()
        assert final["validation"]["correct"], final
    assert final["validation"]["solved"]
    return final


def _deck(http, **params) -> dict:
    response = http.get("/api/deck", params=params)
    assert response.status_code == 200, response.text
    return response.json()


def _single_move_p2_id(http, *, skip: int = 0) -> str:
    """The ``skip``-th one-move puzzle of the p2 ladder."""
    for item in _deck(http, pack="p2")["items"]:
        solution = http.get(
            "/api/solution", params={"puzzle_id": item["id"], "ply": 0}
        ).json()["moves"]
        if len(solution) == 1:
            if skip == 0:
                return item["id"]
            skip -= 1
    raise AssertionError("no one-move puzzle in p2")


# ------------------------------------------------------------------ pages


@pytest.mark.parametrize("path", PAGES)
def test_page_renders_inside_app_shell(http, path):
    response = http.get(path)
    assert response.status_code == 200, path
    html = response.text
    assert 'class="sidebar"' in html and "Your rating" in html
    assert "{{" not in html and "{%" not in html, "unrendered template syntax"
    assert "Traceback" not in html


def test_play_page_has_board_mount_and_deck_context(http):
    html = http.get("/play?pack=p1&track=mate_in_1").text
    assert '<div id="board"></div>' in html
    assert 'id="trainer"' in html
    assert 'data-pack="p1"' in html and 'data-track="mate_in_1"' in html
    assert "/static/js/play.js" in html
    assert 'id="turn-badge"' in html


def test_unknown_pack_page_is_404(http):
    assert http.get("/play?pack=nope").status_code == 404
    assert http.get("/phase0/not-a-chapter").status_code == 404


# ----------------------------------------------------------------- assets


def test_every_referenced_static_asset_resolves(http):
    checked: set[str] = set()
    for path in PAGES:
        for asset in ASSET_RE.findall(http.get(path).text):
            if asset in checked:
                continue
            checked.add(asset)
            assert http.get(asset).status_code == 200, f"{asset} (from {path})"
    assert any(a.endswith("chessboard.css") for a in checked)
    assert any(a.endswith("play.js") for a in checked)


def test_import_map_targets_resolve(http):
    match = IMPORTMAP_RE.search(http.get("/play?pack=p2").text)
    assert match, "base.html lost its import map"
    imports = json.loads(match.group(1))["imports"]
    assert imports
    for key, target in imports.items():
        assert http.get(target).status_code == 200, key


@pytest.mark.parametrize(
    "page",
    ["/play?pack=p2", "/phase0/fork", "/admin/phase0/fork", "/admin/puzzles"],
)
def test_es_module_import_graph_is_complete(http, page):
    """Follow relative imports from each page's entry scripts."""
    entries = MODULE_SRC_RE.findall(http.get(page).text)
    pending = list(entries)
    seen: set[str] = set()
    while pending:
        path = pending.pop()
        if path in seen:
            continue
        seen.add(path)
        response = http.get(path)
        assert response.status_code == 200, f"missing module {path}"
        for rel in IMPORT_RE.findall(response.text):
            pending.append(posixpath.normpath(posixpath.join(posixpath.dirname(path), rel)))
    if page == "/play?pack=p2":
        assert "/static/js/play.js" in seen
        assert any("Chessboard.js" in p for p in seen)
        assert "/static/vendor/chess.js" in seen


# ------------------------------------------------------------------ decks


@pytest.mark.parametrize("pack", DECK_PACKS)
def test_deck_lists_loadable_puzzles(http, pack):
    deck = _deck(http, pack=pack)
    assert deck["count"] == deck["total"] > 0
    ids = [item["id"] for item in deck["items"]]
    assert len(ids) == len(set(ids)), "duplicate puzzle ids in deck"

    puzzle = http.get(f"/api/puzzle/{ids[0]}").json()["puzzle"]
    board = chess.Board(puzzle["start_fen"])
    assert board.is_valid()
    assert puzzle["orientation"] == ("w" if board.turn == chess.WHITE else "b")
    assert puzzle["solver_moves"] >= 1


def test_every_part1_track_has_a_playable_deck(http):
    deck = _deck(http, pack="p1", track="all")
    seen_tracks = {item["track"] for item in deck["items"]}
    assert len(seen_tracks) >= 10
    for track in sorted(seen_tracks):
        per_track = _deck(http, pack="p1", track=track)
        assert per_track["count"] > 0, track
        assert http.get(f"/play?pack=p1&track={track}").status_code == 200


def test_test_decks_hide_answers_metadata(http):
    p3 = _deck(http, pack="p3")["items"][0]
    assert p3["rating"] is None and p3["themes"] is None
    puzzle = http.get(f"/api/puzzle/{p3['id']}").json()["puzzle"]
    assert puzzle["rating"] is None and puzzle["themes"] is None


def test_prealignment_reveals_rating_and_tags_only_after_a_try(http):
    hidden = ("rating", "themes", "track", "subtheme")
    deck = _deck(http, pack="pre", set=9)
    assert all(item[k] is None for item in deck["items"] for k in hidden)
    first = deck["items"][0]["id"]
    assert all(http.get(f"/api/puzzle/{first}").json()["puzzle"][k] is None for k in hidden)

    _play_solution(http, first)

    item = next(i for i in _deck(http, pack="pre", set=9)["items"] if i["id"] == first)
    assert item["rating"] is not None and item["themes"]
    assert http.get(f"/api/puzzle/{first}").json()["puzzle"]["rating"] is not None


def test_play_page_ships_the_turn_bar_with_a_next_button(http):
    html = http.get("/play?pack=p2").text
    assert 'id="turn-bar"' in html and 'id="turn-next-btn"' in html


def test_prealignment_hub_lists_ten_sets_without_ratings(http):
    html = http.get("/prealignment").text
    assert html.count("data-pre-set=") == 10
    assert not re.search(r"Rated \d", html)


# ------------------------------------------------------------- playability


def test_wrong_move_is_rejected_then_right_move_solves(http):
    puzzle_id = _single_move_p2_id(http)
    wrong = _first_solver_move_wrong(puzzle_id, http)

    bad = http.post(
        "/api/attempt", json={"puzzle_id": puzzle_id, "uci": wrong, "ply": 0}
    ).json()
    assert bad["validation"]["correct"] is False
    assert bad["recorded"] is None

    good = _play_solution(http, puzzle_id, wrong_moves=1)
    assert good["first_try"] is False
    assert good["recorded"]["state"]["solved"] == 0, "assisted solve is a mistake"
    assert puzzle_id in {i["id"] for i in _deck(http, mode="mistakes")["items"]}


def test_hint_points_at_the_solution_move(http):
    puzzle_id = _single_move_p2_id(http)
    hint = http.get("/api/hint", params={"puzzle_id": puzzle_id, "ply": 0}).json()
    solution = http.get(
        "/api/solution", params={"puzzle_id": puzzle_id, "ply": 0}
    ).json()["moves"][0]["uci"]
    assert hint["from"] + hint["to"] == solution[:4]


def test_multi_move_puzzle_plays_through_opponent_replies(http):
    for item in _deck(http, pack="p1", track="all")["items"]:
        moves = http.get(
            "/api/solution", params={"puzzle_id": item["id"], "ply": 0}
        ).json()["moves"]
        if len(moves) >= 3:
            break
    else:
        pytest.fail("no multi-move puzzle found")

    first = http.post(
        "/api/attempt",
        json={"puzzle_id": item["id"], "uci": moves[0]["uci"], "ply": 0},
    ).json()
    assert first["validation"]["correct"]
    assert first["validation"]["solved"] is False
    assert first["validation"]["reply"]["uci"] == moves[1]["uci"]
    assert first["validation"]["next_ply"] == 2


def test_clean_solve_shows_up_in_progress_pages(http):
    puzzle_id = _single_move_p2_id(http, skip=1)
    before = _deck(http, pack="p2", filter="solved")["count"]
    result = _play_solution(http, puzzle_id, elapsed_ms=1800)

    assert result["first_try"] is True
    assert result["recorded"]["state"]["solved"] == 1
    assert _deck(http, pack="p2", filter="solved")["count"] == before + 1
    assert puzzle_id in {i["id"] for i in _deck(http, mode="solved")["items"]}
    assert puzzle_id in http.get("/review").text
    assert http.get("/stats").status_code == 200


def test_revealing_a_puzzle_records_a_mistake(http):
    puzzle_id = _deck(http, pack="p2")["items"][-1]["id"]
    finished = http.post(
        "/api/finish", json={"puzzle_id": puzzle_id, "result": "revealed"}
    )
    assert finished.status_code == 200
    state = finished.json()["recorded"]["state"]
    assert state["revealed"] == 1 and state["solved"] == 0
    assert puzzle_id in {i["id"] for i in _deck(http, mode="due")["items"]}


# ----------------------------------------------------------------- phase 0


def test_phase0_lesson_example_can_be_completed(http):
    html = http.get("/phase0/mate_in_1").text
    payload = re.search(
        r'<script id="phase0-chapter-data" type="application/json">(.*?)</script>',
        html,
        re.DOTALL,
    )
    assert payload
    examples = json.loads(payload.group(1))["examples"]
    assert len(examples) == 5
    example = examples[0]
    assert chess.Board(example["start_fen"]).is_valid()

    solution = http.get(
        "/api/phase0/solution", params={"example_id": example["id"], "ply": 0}
    ).json()
    done = False
    for ply in range(0, len(solution["moves"]), 2):
        body = http.post(
            "/api/phase0/attempt",
            json={
                "example_id": example["id"],
                "uci": solution["moves"][ply]["uci"],
                "ply": ply,
            },
        ).json()
        assert body["validation"]["correct"]
        done = body["completed"]
    assert done
    assert example["id"] in http.get("/phase0/mate_in_1").text


# ------------------------------------------------------ settings / portability


def test_export_reset_import_round_trip(http):
    exported = http.get("/api/export")
    assert exported.status_code == 200
    assert "attachment" in exported.headers["content-disposition"]
    snapshot = exported.json()
    assert snapshot["tables"]["puzzle_state"], "earlier tests should have progress"

    assert http.post("/api/reset", json={"confirm": "nope"}).status_code == 400
    assert http.post("/api/reset", json={"confirm": "RESET"}).json()["ok"]
    assert http.get("/api/export").json()["tables"]["puzzle_state"] == []

    restored = http.post("/api/import", json=snapshot)
    assert restored.status_code == 200
    assert restored.json()["imported"]["puzzle_state"] == len(
        snapshot["tables"]["puzzle_state"]
    )
    assert (
        http.get("/api/export").json()["tables"]["puzzle_state"]
        == snapshot["tables"]["puzzle_state"]
    )


def test_import_rejects_garbage(http):
    assert http.post("/api/import", content=b"not json").status_code == 400
    assert http.post("/api/import", json={"tables": []}).status_code == 400
