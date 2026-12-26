/**
 * Single JS source of truth for pack identifiers and rules.
 * Mirrors `app/domain/packs.py` — verified by tests/test_core.py.
 */
export const K_FACTOR = 24;
export const K_FACTOR_P2 = 2;
export const START_RATING = 1500;

export const LEGACY_PACK_MAP = {
  p0_tagged: "p1_tagged",
  p0_mixed: "p1_mixed",
  p0_learn: "p1_learn",
  p1: "p2_1",
  p2: "p3_2",
  p3: "p3_3",
};

export const PACK_TITLES = {
  p1_tagged: "Tagged check",
  p1_mixed: "Untagged test",
  p1_learn: "Lesson example",
  pre: "Pre-alignment",
  p2_1: "Thematic Practice",
  p3_1: "Daily Mixed Sets",
  p3_2: "Mixed Ladder",
  p3_3: "Final Practice Test",
  pv_0: "Visualize · V.0 Trial",
  pv_1: "Visualize · V.1 Elementary",
};

export const PACK_CODES = {
  p1_tagged: "1.2",
  p1_mixed: "1.3",
  p2_1: "2.1",
  p3_1: "3.1",
  p3_2: "3.2",
  p3_3: "3.3",
  pre: "Pre",
  pv_0: "V.0",
  pv_1: "V.1",
};

export const SET_PACKS = new Set(["pre", "p3_1", "p3_2", "p3_3", "pv_1"]);
export const ALL_PACKS = ["pre", "p2_1", "p1_tagged", "p1_mixed", "p3_1", "p3_2", "p3_3", "pv_0", "pv_1"];
export const THEMES_VISIBLE = new Set(["p2_1", "p1_tagged", "pv_0", "mixed"]);
export const RATING_HIDDEN = new Set(["p3_3", "p1_mixed", "pre"]);
export const REVEAL_WHEN_TRIED = new Set(["pre"]);

export function normalizePack(pack) {
  if (!pack) return pack;
  return LEGACY_PACK_MAP[pack] || pack;
}

export function setLabel(pack, number) {
  return (pack === "p3_2" || pack === "p3_3") && Number(number) === 1
    ? "Starter Set"
    : `Set ${number}`;
}

export function showsThemes(pack, reveal = false) {
  return reveal || THEMES_VISIBLE.has(pack);
}

export function showsRating(pack, reveal = false) {
  return reveal || !RATING_HIDDEN.has(pack);
}

export function revealsWhenTried(pack) {
  return REVEAL_WHEN_TRIED.has(pack);
}
