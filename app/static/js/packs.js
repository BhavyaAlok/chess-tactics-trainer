/**
 * Single JS source of truth for pack identifiers and rules.
 * Mirrors `app/domain/packs.py` — verified by tests/test_core.py.
 */
export const K_FACTOR = 24;
export const K_FACTOR_P2 = 2;
export const START_RATING = 1500;
export const HISTORY_CAP = 7;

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
  p2_1: "Thematic Practice",
  p3_1: "Daily Mixed Sets",
  p3_2: "Mixed Ladder",
  p3_3: "Final Practice Test",
  pv_0: "Visualize · V.0 Trial",
  pv_1: "Visualize · V.1 Elementary",
};

export const PACK_SUBTITLES = {
  p1_tagged: "Tagged readiness check: 50 positions (unrated).",
  p1_mixed: "Untagged test: 100 shuffled positions (unrated).",
  p2_1: "Solve each position. The track's difficulty climbs as you go.",
  p3_1: "Daily mixed sets.",
  p3_2: "Mixed ladder.",
  p3_3: "Final practice test.",
  pv_0: "First 10 motifs at 1–3 plies before the tactic (unrated, tags shown).",
  pv_1: "9 rating bands × 4 sets of 9 puzzles at 1–7 plies (unrated, Show tag available).",
};

export const PACK_CODES = {
  p1_tagged: "1.2",
  p1_mixed: "1.3",
  p2_1: "2.1",
  p3_1: "3.1",
  p3_2: "3.2",
  p3_3: "3.3",
  pv_0: "V.0",
  pv_1: "V.1",
};

export const PACK_META = {
  p1_tagged: { badge: "TAGGED CHECK", badgeTone: "blue", backUrl: "/phase1", navUrl: "/phase1" },
  p1_mixed: { badge: "UNTAGGED TEST", badgeTone: "purple", backUrl: "/phase1", navUrl: "/phase1" },
  p2_1: { badge: "PRACTICE", badgeTone: "green", backUrl: "/phase2", navUrl: "/phase2" },
  p3_1: { badge: "SET", badgeTone: "blue", backUrl: "/phase3/1", navUrl: "/phase3", defaultSets: 180 },
  p3_2: { badge: "SET", badgeTone: "blue", backUrl: "/phase3/2", navUrl: "/phase3", defaultSets: 123 },
  p3_3: { badge: "SET", badgeTone: "purple", backUrl: "/phase3/3", navUrl: "/phase3", defaultSets: 123 },
  pv_0: { badge: "V.0", badgeTone: "green", backUrl: "/visualize/0", navUrl: "/visualize" },
  pv_1: { badge: "V.1", badgeTone: "blue", backUrl: "/visualize/1", navUrl: "/visualize", defaultSets: 36 },
};

export const MODE_TITLES = { mistakes: "Mistake Notebook" };
export const MODE_SUBTITLES = { mistakes: "Solve independently twice to resolve a failure." };
export const MIXED_VIEW = "mixed";
export const PHASE1_PACKS = ["p1_tagged", "p1_mixed"];
export const PHASE3_PACKS = ["p3_1", "p3_2", "p3_3"];

export const SET_PACKS = new Set(["p3_1", "p3_2", "p3_3", "pv_1"]);
export const ALL_PACKS = ["p2_1", "p1_tagged", "p1_mixed", "p3_1", "p3_2", "p3_3", "pv_0", "pv_1"];
export const THEMES_VISIBLE = new Set(["p2_1", "p1_tagged", "pv_0", "mixed"]);
export const RATING_HIDDEN = new Set(["p3_3", "p1_mixed"]);

export function normalizePack(pack) {
  if (!pack) return pack;
  return LEGACY_PACK_MAP[pack] || pack;
}

export function setLabel(pack, number) {
  return (pack === "p3_2" || pack === "p3_3") && Number(number) === 1
    ? "Starter Set"
    : `Set ${number}`;
}

export function parseSetNo(value, maxSets = null) {
  if (typeof value === "number") {
    if (!Number.isInteger(value) || value < 1) return null;
    return maxSets != null && value > maxSets ? null : value;
  }
  const s = String(value ?? "").trim();
  if (!/^\d+$/.test(s)) return null;
  const n = Number(s);
  if (!Number.isSafeInteger(n) || n < 1) return null;
  return maxSets != null && n > maxSets ? null : n;
}

export function isPhaseV(pack) {
  return Boolean(pack) && pack.startsWith("pv_");
}

export function isRated(pack) {
  return Boolean(pack) && !pack.startsWith("p1_") && !pack.startsWith("pv_");
}

export function kFactorFor(pack) {
  return pack === "p2_1" ? K_FACTOR_P2 : K_FACTOR;
}

export function packBackUrl(pack) {
  return PACK_META[pack]?.backUrl || "/review";
}

export function packNavUrl(pack) {
  return PACK_META[pack]?.navUrl || null;
}

export function packBadge(pack, setNo = null, mode = null) {
  if (mode) return { tone: "green", text: mode };
  const meta = PACK_META[pack];
  if (!meta) return { tone: "green", text: pack ? pack.toUpperCase() : "review" };
  return {
    tone: meta.badgeTone,
    text: SET_PACKS.has(pack) ? `SET ${setNo || 1}` : meta.badge,
  };
}

export function showsThemes(pack, reveal = false) {
  return reveal || THEMES_VISIBLE.has(pack);
}

export function showsRating(pack, reveal = false) {
  return reveal || !RATING_HIDDEN.has(pack);
}
