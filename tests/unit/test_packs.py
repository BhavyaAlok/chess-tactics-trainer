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
        (packs.P0_TAGGED, True, True),
        (packs.P0_MIXED, False, False),
        (packs.MIXED_VIEW, True, True),
    ],
)
def test_visibility_by_pack(pack, themes, rating):
    assert packs.shows_themes(pack) is themes
    assert packs.shows_rating(pack) is rating


@pytest.mark.parametrize("pack", [packs.P2, packs.P3, packs.P0_MIXED])
def test_reveal_shows_everything(pack):
    assert packs.shows_themes(pack, reveal=True)
    assert packs.shows_rating(pack, reveal=True)


def test_only_phase0_is_unrated():
    assert [p for p in (*packs.CURRICULUM_PACKS, *packs.PHASE0_PACKS) if not packs.is_rated(p)] == list(
        packs.PHASE0_PACKS
    )
    assert not packs.is_phase0(None)
    assert not packs.is_phase0("")


def test_every_pack_has_title_subtitle_and_order():
    for pack in (*packs.CURRICULUM_PACKS, *packs.PHASE0_PACKS):
        assert packs.PACK_TITLES[pack]
        assert packs.PACK_SUBTITLES[pack]
        assert packs.ORDER_FIELD[pack].endswith("_index")


def test_every_review_mode_has_a_heading():
    assert set(packs.REVIEW_MODES) == set(packs.MODE_TITLES) == set(packs.MODE_SUBTITLES)
