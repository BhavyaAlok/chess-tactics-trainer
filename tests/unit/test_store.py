"""Pack store: loading, ordering, id resolution and admin swaps."""
from __future__ import annotations

import json

import pytest

from app.content import admin_state
from app.content import store as store_module
from app.content.store import store
from app.domain import packs
from app.services.custom_puzzles import build_custom_puzzle
from tactics.config import PART1_TRACKS

CUSTOM_FEN = "6k1/5ppp/8/8/8/8/5PPP/R5K1 w - - 0 1"


@pytest.fixture()
def clean_store(state_dir):
    """A freshly loaded store; reloaded again afterwards so swaps never leak."""
    store.load()
    yield store
    admin_state.reset()
    store.load()


def test_totals_match_the_committed_packs(clean_store):
    assert clean_store.pack_totals() == {
        key: len(clean_store.entries(key)) for key in packs.TRAINING_PACKS
    }
    assert clean_store.pack_totals()[packs.PRE] == 60
    assert clean_store.phase0_totals() == {packs.P0_TAGGED: 50, packs.P0_MIXED: 100}


def test_prealignment_sets_are_ordered_and_summarised(clean_store):
    ordered = clean_store.ordered(packs.PRE)
    keys = [(p["set_index"], p["set_position"]) for p in ordered]
    assert keys == sorted(keys) and len(keys) == 60
    third = clean_store.ordered(packs.PRE, set_no=3)
    assert {p["set_index"] for p in third} == {3} and len(third) == 6
    sets = clean_store.pre_sets()
    assert [s["set_index"] for s in sets] == list(range(1, 11))
    assert all(s["count"] == 6 and set(s) == {"set_index", "count"} for s in sets), (
        "set summaries carry no ratings"
    )


def test_every_entry_is_tagged_with_its_pack_and_slot(clean_store):
    for key in (*packs.CURRICULUM_PACKS, *packs.PHASE0_PACKS):
        for entry in clean_store.entries(key):
            assert entry["pack"] == key and entry["slot_id"] == entry["id"]


def test_ids_are_globally_unique(clean_store):
    ids = [e["id"] for key in clean_store.originals for e in clean_store.originals[key]]
    assert len(ids) == len(set(ids))


@pytest.mark.parametrize("pack", [*packs.CURRICULUM_PACKS, *packs.PHASE0_PACKS])
def test_ordered_is_sorted_by_the_pack_order_field(clean_store, pack):
    field = packs.ORDER_FIELD[pack]
    values = [p[field] for p in clean_store.ordered(pack)]
    assert values == sorted(values) and len(values) == len(set(values))


def test_part1_track_ordering_and_all(clean_store):
    track = PART1_TRACKS[0].key
    ordered = clean_store.ordered(packs.P1, track)
    assert {p["track"] for p in ordered} == {track}
    assert [p["track_index"] for p in ordered] == list(range(len(ordered)))
    assert len(clean_store.ordered(packs.P1, "all")) == len(clean_store.entries(packs.P1))


def test_track_labels_cover_every_configured_track(clean_store):
    labels = clean_store.track_labels()
    assert [t["key"] for t in labels][: len(PART1_TRACKS)] == [t.key for t in PART1_TRACKS]
    assert all(t["present"] > 0 for t in labels)


def test_lookup_of_unknown_ids(clean_store):
    assert clean_store.get("nope") is None
    assert clean_store.resolve("nope") is None
    assert clean_store.phase0_chapter("nope") is None
    assert clean_store.phase0_example("nope") is None


def test_resolve_returns_pack_effective_and_original(clean_store):
    entry = clean_store.entries(packs.P2)[3]
    pack, effective, original = clean_store.resolve(entry["id"])
    assert pack == packs.P2 and effective is entry and original is entry


def test_swap_replaces_the_slot_but_keeps_its_position_and_old_id_resolvable(clean_store):
    slot = clean_store.entries(packs.P1)[7]
    custom = build_custom_puzzle(
        fen_raw=CUSTOM_FEN, moves_raw="a1a8", rating=slot["rating"], themes_raw="backRankMate"
    )
    admin_state.put_custom(custom)
    admin_state.apply_swap(packs.P1, slot["id"], custom["id"])
    clean_store.load()

    effective_ids = [e["id"] for e in clean_store.entries(packs.P1)]
    assert custom["id"] in effective_ids and slot["id"] not in effective_ids
    assert len(effective_ids) == len(clean_store.originals[packs.P1])

    swapped = clean_store.get(custom["id"])
    assert swapped["swapped_from"] == slot["id"]
    assert swapped["curriculum_index"] == slot["curriculum_index"]
    assert swapped["track"] == slot["track"]

    pack, effective, original = clean_store.resolve(slot["id"])
    assert (pack, effective, original["id"]) == (packs.P1, None, slot["id"])
    assert clean_store.get(slot["id"])["id"] == slot["id"], "history stays readable"
    assert slot["id"] not in clean_store.effective_ids()


def test_swap_to_an_unknown_replacement_is_ignored(clean_store):
    slot = clean_store.entries(packs.P2)[0]
    admin_state.apply_swap(packs.P2, slot["id"], "does-not-exist")
    clean_store.load()
    assert clean_store.entries(packs.P2)[0]["id"] == slot["id"]


def test_chapter_lesson_json_overrides_the_built_pack(state_dir, monkeypatch):
    chapters = state_dir / "chapters"
    (chapters / "fork").mkdir(parents=True)
    (chapters / "fork" / "lesson.json").write_text(
        json.dumps(
            {
                "title": "Forks, rewritten",
                "concepts": [{"title": "A concept"}, {"id": "keep", "status": "approved"}],
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(store_module, "PHASE0_CHAPTERS_DIR", chapters)
    store.load()
    try:
        chapter = store.phase0_chapter("fork")
        assert chapter["title"] == "Forks, rewritten"
        assert chapter["tagline"] is not None, "untouched fields keep their built values"
        concepts = chapter["concepts"]
        assert concepts[0]["id"] == "fork_c1" and concepts[0]["status"] == "draft"
        assert concepts[1] == {"id": "keep", "status": "approved"}
    finally:
        monkeypatch.undo()
        store.load()
    assert store.phase0_chapter("fork")["title"] != "Forks, rewritten"


# ------------------------------------------------------------ lesson exercises


def _custom_learn_replacement(clean_store, index: int = 2):
    slot = clean_store.phase0_chapter("mate_in_1")["examples"][index]
    custom = build_custom_puzzle(
        fen_raw=CUSTOM_FEN, moves_raw="a1a8", rating=950, themes_raw="backRankMate"
    )
    admin_state.put_custom(custom)
    admin_state.apply_swap(packs.LEARN, slot["id"], custom["id"])
    clean_store.load()
    return slot, custom


def test_lesson_examples_are_slots_before_any_swap(clean_store):
    for chapter in clean_store.phase0_chapters():
        assert len(chapter["examples"]) == 5
        for ex in chapter["examples"]:
            assert ex["pack"] == packs.LEARN and ex["slot_id"] == ex["id"]
            assert clean_store.learn_slots[ex["id"]] is ex
            assert clean_store.phase0_example(ex["id"]) is ex


def test_swapping_a_lesson_example_keeps_its_position(clean_store):
    slot, custom = _custom_learn_replacement(clean_store)
    examples = clean_store.phase0_chapter("mate_in_1")["examples"]
    assert examples[2]["id"] == custom["id"] and len(examples) == 5
    live = examples[2]
    assert live["swapped_from"] == slot["id"]
    assert live["example_index"] == slot["example_index"]
    assert live["track"] == "mate_in_1" and live["rating"] == 950
    assert live["orientation"] == "w" and live["arrows"]
    assert clean_store.phase0_example(custom["id"]) is live
    assert clean_store.phase0_example(slot["id"]) is None, "the old one is no longer live"


def test_lesson_swaps_resolve_for_the_admin_viewer(clean_store):
    slot, custom = _custom_learn_replacement(clean_store)
    pack, effective, original = clean_store.resolve(custom["id"])
    assert (pack, effective["id"], original["id"]) == (packs.LEARN, custom["id"], slot["id"])
    pack, effective, original = clean_store.resolve(slot["id"])
    assert (pack, effective, original["id"]) == (packs.LEARN, None, slot["id"])
    assert {slot["id"], custom["id"]} <= clean_store.all_ids()
    assert clean_store.get(custom["id"]) is None, "lesson examples are not playable puzzles"


def test_lesson_swap_to_a_puzzle_already_in_use_is_ignored(clean_store):
    slot = clean_store.phase0_chapter("mate_in_1")["examples"][0]
    admin_state.apply_swap(packs.LEARN, slot["id"], clean_store.entries(packs.P2)[0]["id"])
    clean_store.load()
    assert clean_store.phase0_chapter("mate_in_1")["examples"][0]["id"] == slot["id"]


def test_live_entries_cover_packs_and_lessons(clean_store):
    live = list(clean_store.live_entries())
    assert len(live) == sum(len(clean_store.entries(p)) for p in clean_store.packs) + 65
    assert {e["pack"] for e in live} >= {packs.P1, packs.P0_MIXED, packs.LEARN}
