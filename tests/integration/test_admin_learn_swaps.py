"""Admin can replace Phase 0 puzzles (tagged check, untagged test) and lesson exercises."""
from __future__ import annotations

import pytest

from app.content.store import store
from app.domain import packs

CANDIDATE_ID = "candTEST01"  # matches the fake pool in integration/conftest.py
CHAPTER = "mate_in_1"


def _example(index: int = 2) -> dict:
    return store.phase0_chapter(CHAPTER)["examples"][index]


def _swap(client, puzzle_id: str, new_id: str = CANDIDATE_ID):
    return client.post("/api/admin/swap", json={"puzzle_id": puzzle_id, "new_id": new_id})


# ------------------------------------------------------- phase 0 puzzle packs


@pytest.mark.parametrize("pack", [packs.P0_TAGGED, packs.P0_MIXED])
def test_a_phase0_pack_puzzle_can_be_swapped_and_restored(admin_client, pack):
    client, candidate = admin_client
    slot = store.ordered(pack)[4]
    position = [p["id"] for p in store.ordered(pack)].index(slot["id"])

    assert client.get(f"/admin/puzzle/{slot['id']}").status_code == 200
    response = _swap(client, slot["id"])
    assert response.status_code == 200, response.text

    ids = [p["id"] for p in store.ordered(pack)]
    assert ids[position] == CANDIDATE_ID and slot["id"] not in ids
    assert len(ids) == len(store.originals[pack]), "the deck keeps its size"
    deck = client.get("/api/deck", params={"pack": pack}).json()
    assert deck["items"][position]["id"] == CANDIDATE_ID

    restored = client.post("/api/admin/restore", json={"puzzle_id": slot["id"]})
    assert restored.json()["removed"] is True
    assert [p["id"] for p in store.ordered(pack)][position] == slot["id"]


def test_replacing_a_hidden_deck_puzzle_keeps_ratings_and_tags_hidden(admin_client):
    client, _ = admin_client
    slot = store.ordered(packs.P0_MIXED)[0]
    _swap(client, slot["id"])
    item = client.get("/api/deck", params={"pack": packs.P0_MIXED}).json()["items"][0]
    assert item["id"] == CANDIDATE_ID
    assert item["rating"] is None and item["themes"] is None and item["track"] is None
    public = client.get(f"/api/puzzle/{CANDIDATE_ID}").json()["puzzle"]
    assert public["rating"] is None and public["themes"] is None


# ------------------------------------------------------- lesson exercises


def test_chapter_page_lists_every_exercise_with_a_replace_link(admin_client):
    client, _ = admin_client
    html = client.get(f"/admin/phase0/{CHAPTER}").text
    examples = store.phase0_chapter(CHAPTER)["examples"]
    assert len(examples) == 5
    for ex in examples:
        assert f'href="/admin/puzzle/{ex["id"]}"' in html
    assert "Review / replace" in html


def test_an_exercise_opens_in_the_admin_viewer(admin_client):
    client, _ = admin_client
    ex = _example()
    page = client.get(f"/admin/puzzle/{ex['id']}")
    assert page.status_code == 200
    assert ex["id"] in page.text
    assert f'href="/admin/phase0/{CHAPTER}"' in page.text, "links back to the chapter"


def test_an_exercise_can_be_replaced_and_played_in_the_lesson(admin_client):
    client, candidate = admin_client
    before = [e["id"] for e in store.phase0_chapter(CHAPTER)["examples"]]
    slot = _example(2)

    response = _swap(client, slot["id"])
    assert response.status_code == 200, response.text
    assert response.json()["redirect"] == f"/admin/puzzle/{CANDIDATE_ID}"

    after = store.phase0_chapter(CHAPTER)["examples"]
    assert [e["id"] for e in after] == [*before[:2], CANDIDATE_ID, *before[3:]]
    swapped = after[2]
    assert swapped["example_index"] == slot["example_index"]
    assert swapped["swapped_from"] == slot["id"] and swapped["pack"] == packs.LEARN
    assert swapped["orientation"] in ("w", "b") and swapped["arrows"], "annotations rebuilt"

    lesson = client.get(f"/phase0/{CHAPTER}").text
    assert CANDIDATE_ID in lesson and slot["id"] not in lesson

    played = client.post(
        "/api/phase0/attempt",
        json={"example_id": CANDIDATE_ID, "uci": candidate["moves"][1], "ply": 0},
    ).json()
    assert played["validation"]["correct"]

    admin_page = client.get(f"/admin/phase0/{CHAPTER}").text
    assert "swapped" in admin_page and f"/admin/puzzle/{CANDIDATE_ID}" in admin_page


def test_a_replaced_exercise_can_be_restored(admin_client):
    client, _ = admin_client
    before = [e["id"] for e in store.phase0_chapter(CHAPTER)["examples"]]
    slot = _example(0)
    _swap(client, slot["id"])

    original = client.get(f"/admin/puzzle/{slot['id']}")
    assert original.status_code == 200, "the swapped-out original is still viewable"
    restore = client.post("/api/admin/restore", json={"puzzle_id": slot["id"]})
    assert restore.json()["removed"] is True
    assert [e["id"] for e in store.phase0_chapter(CHAPTER)["examples"]] == before


def test_exercises_cannot_be_swapped_for_puzzles_already_in_use(admin_client):
    client, _ = admin_client
    other = store.phase0_chapter("fork")["examples"][0]["id"]
    in_pack = store.entries(packs.P0_TAGGED)[0]["id"]
    for taken in (other, in_pack):
        assert _swap(client, _example()["id"], taken).status_code == 409


def test_a_custom_fen_can_replace_an_exercise(admin_client):
    client, _ = admin_client
    slot = _example(1)
    created = client.post(
        "/api/admin/custom",
        json={
            "puzzle_id": slot["id"],
            "fen": "6k1/5ppp/8/8/8/8/5PPP/R5K1 w - - 0 1",
            "moves": "Ra8#",
            "rating": 900,
            "themes": "backRankMate",
        },
    )
    assert created.status_code == 200, created.text
    new_id = created.json()["redirect"].rsplit("/", 1)[-1]
    live = store.phase0_example(new_id)
    assert live["example_index"] == slot["example_index"] and live["orientation"] == "w"
    again = client.post(
        "/api/admin/custom",
        json={"puzzle_id": _example(3)["id"], "fen": live["start_fen"], "moves": "Ra8#"},
    )
    assert again.status_code == 409, "the same position cannot appear twice in the lessons"
