"""Pack identity rules: visibility, rating and ordering."""
from __future__ import annotations

import pytest

from app.domain import packs


@pytest.mark.parametrize(
    ("pack", "themes", "rating"),
    [
        (packs.P1, True, True),
        (packs.P2, False, True),
        (packs.P3, False, False),
        (packs.PRE, False, False),
        (packs.P0_TAGGED, True, True),
        (packs.P0_MIXED, False, False),
        (packs.MIXED_VIEW, True, True),
    ],
)
def test_visibility_by_pack(pack, themes, rating):
    assert packs.shows_themes(pack) is themes
    assert packs.shows_rating(pack) is rating


def test_pre_alignment_unlocks_details_only_once_tried():
    assert packs.reveals_when_tried(packs.PRE)
    assert not any(
        packs.reveals_when_tried(p) for p in (packs.P1, packs.P2, packs.P3, packs.P0_MIXED)
    )


@pytest.mark.parametrize("pack", [packs.P2, packs.P3, packs.P0_MIXED, packs.PRE])
def test_reveal_shows_everything(pack):
    assert packs.shows_themes(pack, reveal=True)
    assert packs.shows_rating(pack, reveal=True)


def test_only_phase0_is_unrated():
    every_pack = (*packs.TRAINING_PACKS, *packs.PHASE0_PACKS)
    assert [p for p in every_pack if not packs.is_rated(p)] == list(packs.PHASE0_PACKS)
    assert packs.is_rated(packs.PRE), "Pre-alignment is a rated pack"
    assert not packs.is_phase0(None)
    assert not packs.is_phase0("")


def test_every_pack_has_a_title_and_a_stable_order():
    for pack in (*packs.TRAINING_PACKS, *packs.PHASE0_PACKS):
        assert packs.PACK_TITLES[pack]
    for pack in (*packs.CURRICULUM_PACKS, *packs.PHASE0_PACKS):
        assert packs.PACK_SUBTITLES[pack]
        assert packs.ORDER_FIELD[pack].endswith("_index")
    assert packs.PRE not in packs.ORDER_FIELD, "ordered by (set_index, set_position)"


def test_every_review_mode_has_a_heading():
    assert set(packs.REVIEW_MODES) == set(packs.MODE_TITLES) == set(packs.MODE_SUBTITLES)
