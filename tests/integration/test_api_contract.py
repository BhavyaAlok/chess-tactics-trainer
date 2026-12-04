"""HTTP contract: error paths, input validation, deck filters and headers."""
from __future__ import annotations

import pytest

from app import progress
from app.content.store import store
from app.domain import packs


@pytest.fixture(scope="module")
def client(shared_client):
    return shared_client


@pytest.fixture(scope="module")
def one_move_puzzle(client):
    deck = client.get("/api/deck", params={"pack": packs.P2}).json()
    return next(
        store.get(i["id"])
        for i in deck["items"]
        if len(store.get(i["id"])["solver_moves"]) == 1
    )


def _attempt(client, puzzle, uci=None, **fields):
    return client.post(
        "/api/attempt",
        json={"puzzle_id": puzzle["id"], "uci": uci or puzzle["moves"][1], "ply": 0, **fields},
    )


# --------------------------------------------------------------- not found


@pytest.mark.parametrize(
    ("method", "path", "params"),
    [
        ("get", "/api/puzzle/nope", None),
        ("get", "/api/hint", {"puzzle_id": "nope"}),
        ("get", "/api/solution", {"puzzle_id": "nope"}),
        ("get", "/api/analysis", {"puzzle_id": "nope"}),
        ("get", "/api/phase0/hint", {"example_id": "nope"}),
        ("get", "/api/phase0/solution", {"example_id": "nope"}),
    ],
)
def test_unknown_ids_are_404(client, method, path, params):
    assert getattr(client, method)(path, params=params).status_code == 404


def test_unknown_ids_in_post_bodies_are_404(client):
    assert client.post(
        "/api/attempt", json={"puzzle_id": "nope", "uci": "e2e4"}
    ).status_code == 404
    assert client.post("/api/finish", json={"puzzle_id": "nope"}).status_code == 404
    assert client.post(
        "/api/phase0/attempt", json={"example_id": "nope", "uci": "e2e4"}
    ).status_code == 404


@pytest.mark.parametrize("path", ["/play?pack=nope", "/phase0/nope", "/admin/puzzle/nope"])
def test_unknown_pages_are_404(client, path):
    assert client.get(path).status_code == 404


def test_review_modes_need_no_pack(client):
    for mode in packs.REVIEW_MODES:
        assert client.get("/play", params={"mode": mode}).status_code == 200
        assert client.get("/api/deck", params={"mode": mode}).json()["pack"] is None


# -------------------------------------------------------------- validation


def test_missing_required_parameters_are_422(client):
    assert client.get("/api/hint").status_code == 422
    assert client.post("/api/attempt", json={"uci": "e2e4"}).status_code == 422


@pytest.mark.parametrize("field", ["ply", "elapsed_ms", "hints", "wrong_moves"])
def test_negative_numbers_are_rejected(client, one_move_puzzle, field):
    assert _attempt(client, one_move_puzzle, **{field: -1}).status_code == 422


@pytest.mark.parametrize("ply", [1, 3, 99, -2])
def test_bad_plies_are_400(client, one_move_puzzle, ply):
    for path in ("/api/hint", "/api/solution", "/api/analysis"):
        if path == "/api/analysis" and ply % 2 == 1 and ply <= 1:
            continue  # analysis links accept any ply inside the line
        response = client.get(path, params={"puzzle_id": one_move_puzzle["id"], "ply": ply})
        assert response.status_code == 400, (path, ply)


def test_attempt_rejects_a_ply_past_the_solution(client, one_move_puzzle):
    assert _attempt(client, one_move_puzzle, ply=4).status_code in (400, 422)


def test_finish_only_accepts_reveal_or_skip(client, one_move_puzzle):
    response = client.post(
        "/api/finish", json={"puzzle_id": one_move_puzzle["id"], "result": "solved"}
    )
    assert response.status_code == 400


def test_session_endpoint_records_and_returns_an_id(client):
    body = {"pack": "p2", "started_at": "2026-01-01T00:00:00+00:00", "total": 4, "solved": 3}
    first = client.post("/api/session", json=body)
    assert first.status_code == 200
    second = client.post("/api/session", json=body)
    assert second.json()["id"] == first.json()["id"] + 1
    assert client.post("/api/session", json={"pack": "p2"}).status_code == 422


# ---------------------------------------------------------------- gameplay


def test_garbage_and_illegal_moves_are_reported_not_recorded(client, one_move_puzzle):
    garbage = _attempt(client, one_move_puzzle, uci="zzzz").json()
    assert garbage["validation"] == {"correct": False, "legal": False, "reason": "invalid"}
    illegal = _attempt(client, one_move_puzzle, uci="a1a1").json()
    assert illegal["validation"]["reason"] in ("invalid", "illegal")
    assert progress.get_state(one_move_puzzle["id"]) is None


def test_skip_without_mistakes_leaves_no_trace_but_skip_after_mistakes_does(client):
    deck = client.get("/api/deck", params={"pack": packs.P3}).json()["items"]
    clean, messy = (store.get(i["id"]) for i in deck[10:12])

    skipped = client.post("/api/finish", json={"puzzle_id": clean["id"], "result": "skipped"}).json()
    assert skipped["recorded"] is None
    assert progress.get_state(clean["id"]) is None

    skipped = client.post(
        "/api/finish",
        json={"puzzle_id": messy["id"], "result": "skipped", "wrong_moves": 2},
    ).json()
    assert skipped["recorded"]["state"]["last_result"] == "missed"
    assert "note_after" not in skipped


def test_revealing_does_not_leak_into_the_solve_response_shape(client):
    deck = client.get("/api/deck", params={"pack": packs.P3}).json()["items"]
    puzzle = store.get(deck[20]["id"])
    revealed = client.post("/api/finish", json={"puzzle_id": puzzle["id"]}).json()
    assert revealed["recorded"]["state"]["revealed"] == 1
    assert {"themes", "rating", "note_after"} <= set(revealed)


def test_solving_response_carries_what_the_ui_shows_after_a_solve(client):
    deck = client.get("/api/deck", params={"pack": packs.P1, "track": "mate_in_1"}).json()
    puzzle = store.get(deck["items"][4]["id"])
    body = _attempt(client, puzzle, elapsed_ms=900).json()
    assert body["first_try"] is True and body["mate_in"] == 1
    assert body["themes"] and body["rating"] == puzzle["rating"]
    assert body["recorded"]["state"]["solved"] == 1


def test_hint_never_reveals_more_than_the_next_move(client, one_move_puzzle):
    hint = client.get("/api/hint", params={"puzzle_id": one_move_puzzle["id"]}).json()
    assert set(hint) == {"from", "to", "promotion", "san"}


# ------------------------------------------------------------------- decks


def test_deck_filters_partition_the_deck(client):
    deck = client.get("/api/deck", params={"pack": packs.P2}).json()
    new = client.get("/api/deck", params={"pack": packs.P2, "filter": "new"}).json()
    solved = client.get("/api/deck", params={"pack": packs.P2, "filter": "solved"}).json()
    unsolved = client.get("/api/deck", params={"pack": packs.P2, "filter": "unsolved"}).json()
    assert deck["total"] == new["total"] == solved["total"]
    assert solved["count"] + unsolved["count"] == deck["count"]
    assert new["count"] <= unsolved["count"]
    assert [i["index"] for i in solved["items"]] == list(range(solved["count"]))


def test_unknown_filter_behaves_like_all(client):
    all_items = client.get("/api/deck", params={"pack": packs.P2}).json()["count"]
    assert client.get(
        "/api/deck", params={"pack": packs.P2, "filter": "whatever"}
    ).json()["count"] == all_items


def test_review_decks_ignore_filters_and_expose_ratings_and_themes(client):
    deck = client.get("/api/deck", params={"mode": "solved", "filter": "new"}).json()
    assert deck["title"] == packs.MODE_TITLES["solved"]
    assert deck["count"] == deck["total"]
    assert all(i["rating"] is not None for i in deck["items"])


def test_p3_and_phase0_mixed_decks_never_leak_metadata(client):
    for pack in (packs.P3, packs.P0_MIXED):
        for item in client.get("/api/deck", params={"pack": pack}).json()["items"][:20]:
            assert item["rating"] is None and item["themes"] is None and item["track"] is None


# --------------------------------------------------------------- portability


def test_import_failures_are_400_and_do_not_clobber_progress(client):
    before = client.get("/api/export").json()["tables"]
    assert client.post("/api/import", content=b"{oops").status_code == 400
    assert client.post("/api/import", json=[1, 2]).status_code == 400
    assert client.post(
        "/api/import", json={"tables": {"puzzle_state": [{"bogus": 1}]}}
    ).status_code == 400
    assert client.post(
        "/api/import", json={"tables": {"puzzle_state": [{"puzzle_id": "x"}]}}
    ).status_code == 400
    assert client.get("/api/export").json()["tables"] == before


def test_reset_requires_the_exact_confirmation(client):
    for confirm in ("", "reset", "RESET "):
        assert client.post("/api/reset", json={"confirm": confirm}).status_code == 400
    assert client.post("/api/reset", json={}).status_code == 422


# ----------------------------------------------------------------- headers


def test_our_js_and_css_must_revalidate_but_vendor_files_may_cache(client):
    assert client.get("/static/js/play.js").headers["cache-control"] == "no-cache"
    assert client.get("/static/css/base.css").headers["cache-control"] == "no-cache"
    assert "no-cache" not in client.get("/static/vendor/chess.js").headers.get("cache-control", "")


def test_pages_use_the_content_fingerprint_for_cache_busting(client):
    from app.templating import ASSET_VERSION

    assert f"play.js?v={ASSET_VERSION}" in client.get("/play?pack=p2").text
