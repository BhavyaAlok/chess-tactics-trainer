"""Admin JSON endpoints: notes, candidate search, state and swap edge cases."""
from __future__ import annotations

import pytest

from app import progress
from app.content.store import store
from app.domain import packs

CANDIDATE_ID = "candTEST01"  # matches the fake pool in integration/conftest.py


def _slot(index: int = 5) -> str:
    return store.entries(packs.P1)[index]["id"]


def test_note_is_saved_trimmed_and_shown_to_the_learner(admin_client):
    client, _ = admin_client
    puzzle_id = _slot()
    saved = client.post(
        "/api/admin/note",
        json={"puzzle_id": puzzle_id, "before": " Look for checks ", "after": "Rook lift!"},
    ).json()
    assert saved["note"] == {"before": "Look for checks", "after": "Rook lift!"}

    public = client.get(f"/api/puzzle/{puzzle_id}").json()["puzzle"]
    assert public["note_before"] == "Look for checks"
    assert public["note_after"] == "", "the explanation stays hidden until the puzzle is done"

    solution = client.get("/api/solution", params={"puzzle_id": puzzle_id}).json()["moves"]
    response = {}
    for ply in range(0, len(solution), 2):
        response = client.post(
            "/api/attempt", json={"puzzle_id": puzzle_id, "uci": solution[ply]["uci"], "ply": ply}
        ).json()
    assert response["note_after"] == "Rook lift!"


def test_empty_note_clears_it(admin_client):
    client, _ = admin_client
    puzzle_id = _slot()
    client.post("/api/admin/note", json={"puzzle_id": puzzle_id, "before": "x"})
    client.post("/api/admin/note", json={"puzzle_id": puzzle_id, "before": "", "after": ""})
    assert client.get(f"/api/puzzle/{puzzle_id}").json()["puzzle"]["note_before"] == ""
    assert client.post("/api/admin/note", json={"puzzle_id": "nope"}).status_code == 404


def test_candidates_endpoint_annotates_and_omits_thumbnails(admin_client):
    client, candidate = admin_client
    body = client.get("/api/admin/candidates", params={"puzzle_id": _slot()}).json()
    assert body["count"] == 1 and body["pool"]["count"] == 1
    item = body["items"][0]
    assert item["id"] == candidate["id"] and "svg" not in item
    assert item["delta"] == item["rating"] - body["rating"]
    assert item["solver_count"] == len(item["solver_moves"])
    assert client.get("/api/admin/candidates", params={"puzzle_id": "nope"}).status_code == 404


def test_state_endpoint_reflects_swaps_pending_and_audit(admin_client):
    client, _ = admin_client
    slot = _slot()
    client.post("/api/admin/pending", json={"puzzle_id": slot, "pending": True})
    client.post("/api/admin/swap", json={"puzzle_id": slot, "new_id": CANDIDATE_ID})
    state = client.get("/api/admin/state").json()
    assert state["pending"] == [slot]
    assert state["swaps"] == {packs.P1: {slot: CANDIDATE_ID}}
    assert [e["action"] for e in state["audit"]] == ["pending", "swap"]


def test_swapping_in_the_current_replacement_is_a_noop(admin_client):
    client, _ = admin_client
    slot = _slot()
    client.post("/api/admin/swap", json={"puzzle_id": slot, "new_id": CANDIDATE_ID})
    again = client.post("/api/admin/swap", json={"puzzle_id": slot, "new_id": CANDIDATE_ID})
    assert again.status_code == 200
    assert len(client.get("/api/admin/state").json()["audit"]) == 1


def test_swap_errors(admin_client):
    client, _ = admin_client
    slot = _slot()
    assert client.post(
        "/api/admin/swap", json={"puzzle_id": "nope", "new_id": CANDIDATE_ID}
    ).status_code == 404
    taken = store.entries(packs.P2)[0]["id"]  # the fake pool accepts any id except live pack ids
    response = client.post("/api/admin/swap", json={"puzzle_id": slot, "new_id": taken})
    assert response.status_code == 409


def test_swapping_a_slot_does_not_disturb_learner_progress(admin_client):
    client, _ = admin_client
    slot = store.entries(packs.P1)[2]
    progress.record_completion(
        puzzle_id=slot["id"], pack=packs.P1, track=slot["track"], result="missed",
        first_try=False, elapsed_ms=1, hints=0, wrong_moves=1, ply=2,
        puzzle_rating=slot["rating"],
    )  # fmt: skip
    client.post("/api/admin/swap", json={"puzzle_id": slot["id"], "new_id": CANDIDATE_ID})
    assert progress.get_state(slot["id"])["wrong"] == 1
    mistakes = client.get("/api/deck", params={"mode": "mistakes"}).json()
    assert slot["id"] in {i["id"] for i in mistakes["items"]}, "history still resolves"


@pytest.mark.parametrize(
    "path", ["/admin/puzzles?pack=p9", "/admin/puzzles?pack=pre", "/admin/puzzles?pack=p0_learn"]
)
def test_admin_listing_rejects_unknown_packs(admin_client, path):
    client, _ = admin_client
    assert client.get(path).status_code == 404


@pytest.mark.parametrize("pack", [packs.P0_TAGGED, packs.P0_MIXED])
def test_admin_listing_includes_phase0_packs(admin_client, pack):
    client, _ = admin_client
    page = client.get(f"/admin/puzzles?pack={pack}")
    assert page.status_code == 200
    assert store.entries(pack)[0]["id"] in page.text


def test_admin_listing_survives_odd_paging_inputs(admin_client):
    client, _ = admin_client
    for query in ("page=0", "page=9999", "per_page=1", "q=%20", "rating_min=3000"):
        assert client.get(f"/admin/puzzles?{query}").status_code == 200, query
