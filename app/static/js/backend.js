/**
 * Dual-mode content & progress adapter.
 * JavaScript (engine.js) owns all gameplay rules in both runtimes.
 * Local FastAPI serves effective content & persists prepared mutations in SQLite.
 * Static GitHub Pages reads bundled JSON & persists prepared mutations in IndexedDB.
 */
import {
  commitPrepared,
  erase,
  openDatabase,
  replaceDatabase,
  snapshot,
} from "./database.js";
import {
  nextPuzzleState,
  matchesFilter,
  orderPackEntries,
  projectDeckItem,
  publicPuzzle,
  ratingChange,
  selectMistakeStates,
} from "./engine.js";
import {
  ALL_PACKS,
  MIXED_VIEW,
  MODE_TITLES,
  PACK_TITLES,
  SET_PACKS,
  START_RATING,
  isRated,
  normalizePack,
  setLabel as packSetLabel,
} from "./packs.js";

export const setLabel = packSetLabel;

let data = { tables: { meta: [], puzzle_state: [], phase0_learn_progress: [] } };
if (isStaticMode()) {
  try {
    await openDatabase(normalizePack);
    const page = document.body.dataset.page;
    const stores = ["meta"];
    if (
      document.getElementById("trainer") ||
      document.getElementById("visualize-payload") ||
      (page === "phase1" && !document.getElementById("training-view"))
    ) {
      stores.push("puzzle_state");
    }
    if (page === "phase1" && !document.getElementById("training-view")) {
      stores.push("phase0_learn_progress");
    }
    data = await snapshot(stores);
  } catch (error) {
    const notice = document.createElement("p");
    notice.className = "panel";
    notice.textContent = "Cannot open saved progress. " + error.message;
    document.querySelector("main").prepend(notice);
    throw error;
  }
}

async function ensureStores(...storeNames) {
  if (!isStaticMode()) return;
  const missing = storeNames.filter((name) => !Array.isArray(data?.tables?.[name]));
  if (!missing.length) return;
  const extra = await snapshot(missing);
  Object.assign(data.tables, extra.tables);
}

let metaPromise = null;
let catalogPromise = null;
let phase0Promise = null;
const packPromises = new Map();
const puzzleCache = new Map();

export function basePath() {
  return typeof window !== "undefined" ? String(window.CTP?.basePath || "").replace(/\/+$/, "") : "";
}

export function isStaticMode() {
  return typeof window !== "undefined" && Boolean(window.CTP?.staticMode);
}

export function appUrl(path) {
  const clean = path.startsWith("/") ? path : `/${path}`;
  return `${basePath()}${clean}`;
}

function nowIso() {
  return new Date().toISOString().replace(/\.\d{3}Z$/, "+00:00");
}

function getUserRating(store) {
  const row = store.tables.meta.find((r) => r.key === "user_rating");
  const parsed = row ? Number.parseInt(row.value, 10) : NaN;
  return Number.isFinite(parsed) ? parsed : START_RATING;
}

async function fetchJson(url, options) {
  const res = await fetch(url, options);
  const text = await res.text();
  let parsed = null;
  if (text) {
    try {
      parsed = JSON.parse(text);
    } catch {
      parsed = null;
    }
  }
  if (!res.ok) {
    const detail = parsed?.detail || parsed?.message || text || res.statusText;
    throw new Error(detail);
  }
  return parsed;
}

function staticJsonUrl(relPath) {
  const ver = typeof window !== "undefined" ? window.CTP?.assetVersion : "";
  return appUrl(relPath) + (ver ? `?v=${encodeURIComponent(ver)}` : "");
}

// ------------------------------------------------------------ content readers

export async function loadStaticMeta() {
  if (!metaPromise) {
    metaPromise = isStaticMode()
      ? fetchJson(staticJsonUrl("/data/meta.json"))
      : loadCatalog().then((cat) => ({
          version: cat.version,
          pack_totals: cat.totals,
          pack_meta: Object.fromEntries(
            Object.entries(cat.sets || {}).map(([k, counts]) => [k, { sets: counts.length }]),
          ),
          track_labels: Object.fromEntries((cat.tracks || []).map((t) => [t.key, t.label])),
        }));
  }
  return metaPromise;
}

export async function loadCatalog() {
  if (!catalogPromise) {
    catalogPromise = fetchJson(
      isStaticMode() ? staticJsonUrl("/data/training.json") : appUrl("/api/content/catalog"),
    );
  }
  return catalogPromise;
}

export async function loadPack(pack) {
  const norm = normalizePack(pack);
  if (!packPromises.has(norm)) {
    const url = isStaticMode()
      ? staticJsonUrl(`/data/packs/${norm}.json`)
      : appUrl(`/api/content/pack/${encodeURIComponent(norm)}`);
    packPromises.set(norm, fetchJson(url));
  }
  return packPromises.get(norm);
}

export async function loadPhase1Chapters() {
  if (!phase0Promise) {
    phase0Promise = fetchJson(
      isStaticMode() ? staticJsonUrl("/data/phase1_chapters.json") : appUrl("/api/content/phase1"),
    );
  }
  return phase0Promise;
}

export async function loadTrialPools() {
  return fetchJson(
    isStaticMode() ? staticJsonUrl("/data/trial-pools.json") : appUrl("/api/content/trial-pools"),
  );
}

export async function loadVisualizeBundle() {
  return fetchJson(
    isStaticMode() ? staticJsonUrl("/data/visualize_v.json") : appUrl("/api/content/visualize"),
  );
}

// ------------------------------------------------------------ puzzle / deck ops

export function getCachedRawPuzzle(puzzleId) {
  return puzzleCache.get(puzzleId) || null;
}

async function getStatesList() {
  if (isStaticMode()) {
    await ensureStores("puzzle_state");
    return data.tables.puzzle_state;
  }
  const snap = await getTraining(false);
  return snap.tables.puzzle_state || [];
}

export async function findPuzzle(puzzleId, packHint = null) {
  if (puzzleCache.has(puzzleId)) return puzzleCache.get(puzzleId);
  const candidates = packHint
    ? [normalizePack(packHint), ...ALL_PACKS]
    : ALL_PACKS;
  const tried = new Set();
  for (const pack of candidates) {
    if (!pack || tried.has(pack)) continue;
    tried.add(pack);
    if (isStaticMode()) {
      const meta = await loadStaticMeta();
      if (!meta.pack_meta?.[pack]) continue;
    }
    try {
      const packData = await loadPack(pack);
      for (const entry of packData.entries || []) puzzleCache.set(entry.id, entry);
      if (puzzleCache.has(puzzleId)) return puzzleCache.get(puzzleId);
    } catch {
      // Optional pack not present in this build/feature config
    }
  }
  return null;
}

export async function fetchDeck({ pack = null, track = null, mode = null, filter = "all", set = null } = {}) {
  const statesList = await getStatesList();
  const states = new Map(statesList.map((s) => [s.puzzle_id, s]));
  let normPack = normalizePack(pack || null);
  let entries = [];
  let title = "";
  let meta = {};

  if (mode === "mistakes") {
    title = MODE_TITLES.mistakes;
    const { puzzles } = await loadCatalog();
    const sourceRows = selectMistakeStates(statesList, {
      catalogPuzzles: puzzles,
      pack: normPack,
      track,
    });
    for (const row of sourceRows) {
      const p = await findPuzzle(row.puzzle_id, row.pack);
      if (p) entries.push(p);
    }
    normPack = null;
  } else {
    if (!normPack) throw new Error("unknown pack");
    const [packData, siteMeta] = await Promise.all([loadPack(normPack), loadStaticMeta()]);
    entries = packData.entries || [];
    for (const e of entries) puzzleCache.set(e.id, e);
    if (SET_PACKS.has(normPack)) {
      entries = orderPackEntries(normPack, entries, { setNo: set });
      if (!entries.length) throw new Error("unknown set");
      const canonical = entries[0]?.set_index || 1;
      title = `${PACK_TITLES[normPack] || normPack} · ${setLabel(normPack, canonical)}`;
    } else if (normPack === "p2_1" && track === "all") {
      entries = orderPackEntries(normPack, entries, { track });
      title = "All Thematic Practice";
    } else if (normPack === "p2_1" && track) {
      entries = orderPackEntries(normPack, entries, { track });
      if (!entries.length) throw new Error("unknown track");
      title = siteMeta.track_labels?.[track] || track;
    } else {
      title = PACK_TITLES[normPack] || normPack;
    }
    meta = packData.meta || siteMeta.pack_meta?.[normPack] || {};
  }

  const visiblePack = normPack || MIXED_VIEW;
  const items = [];
  for (const entry of entries) {
    const state = states.get(entry.id) || null;
    if (!mode && !matchesFilter(state, filter)) continue;
    puzzleCache.set(entry.id, entry);
    items.push(projectDeckItem(entry, items.length, state, visiblePack));
  }

  return {
    pack: normPack,
    track,
    mode,
    filter,
    title,
    count: items.length,
    total: entries.length,
    meta,
    items,
  };
}

export async function fetchPuzzle(puzzleId, packHint = null) {
  const raw = await findPuzzle(puzzleId, packHint);
  if (!raw) throw new Error("unknown puzzle");
  return { puzzle: publicPuzzle(raw, false), raw };
}

// ------------------------------------------------------------ progress storage

export function clientRating() {
  return getUserRating(data);
}

export function clientPhase1CompletedIds(track) {
  return new Set(
    data.tables.phase0_learn_progress
      .filter((r) => r.chapter_key === track)
      .map((r) => r.example_id),
  );
}

export function clientPhase1Summary(meta) {
  const activeExamples = Array.isArray(meta?.active_example_ids)
    ? new Set(meta.active_example_ids)
    : null;
  const completedByChapter = {};
  let learnCompleted = 0;
  for (const r of data.tables.phase0_learn_progress) {
    if (activeExamples && !activeExamples.has(r.example_id)) continue;
    if (!completedByChapter[r.chapter_key]) completedByChapter[r.chapter_key] = new Set();
    if (!completedByChapter[r.chapter_key].has(r.example_id)) {
      completedByChapter[r.chapter_key].add(r.example_id);
      learnCompleted += 1;
    }
  }
  return { learn_completed: learnCompleted, completed_by_chapter: completedByChapter };
}

export async function getCollections() {
  if (isStaticMode()) return (await snapshot(["collections"])).tables.collections;
  return fetchJson(appUrl("/api/collections"));
}

export async function saveCollections(changes) {
  if (isStaticMode()) return commitPrepared({ changes });
  return fetchJson(appUrl("/api/commit"), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ changes }),
    keepalive: true,
  });
}

export async function getTraining(withHistory = false) {
  if (isStaticMode()) {
    const stores = ["meta", "collections", "puzzle_state", "phase0_learn_progress"];
    if (withHistory) stores.push("rating_history");
    const [catalog, { tables }] = await Promise.all([loadCatalog(), snapshot(stores)]);
    return { catalog, tables };
  }
  return fetchJson(appUrl("/api/training" + (withHistory ? "?history=1" : "")));
}

export async function commitOutcome(puzzle, { changes = [], practice_only = false, clean = false, elapsed_ms = 0 } = {}) {
  if (practice_only) {
    if (changes.length) await saveCollections(changes);
    return { ok: true, recorded: changes.length > 0 };
  }
  const now = nowIso();
  let old = null;
  let before = START_RATING;
  if (isStaticMode()) {
    await ensureStores("puzzle_state", "meta");
    old = data.tables.puzzle_state.find((r) => r.puzzle_id === puzzle.id) || null;
    before = getUserRating(data);
  } else {
    const snap = await getTraining(false);
    old = (snap.tables.puzzle_state || []).find((r) => r.puzzle_id === puzzle.id) || null;
    const ratingRow = (snap.tables.meta || []).find((r) => r.key === "user_rating");
    before = ratingRow ? Number.parseInt(ratingRow.value, 10) || START_RATING : START_RATING;
  }

  const state = nextPuzzleState(old, puzzle, { clean, elapsed: elapsed_ms, now });
  const firstLifetime = !old && isRated(normalizePack(puzzle.pack));
  const { delta, after } = firstLifetime
    ? ratingChange(before, puzzle.rating, puzzle.pack, clean)
    : { delta: 0, after: before };

  const payload = {
    changes,
    puzzle_state: state,
    expected_rating: firstLifetime ? before : null,
    rating_after: firstLifetime ? after : null,
    rating_delta: firstLifetime ? delta : null,
    puzzle_rating: firstLifetime ? puzzle.rating : null,
    now,
  };

  const res = isStaticMode()
    ? await commitPrepared(payload)
    : await fetchJson(appUrl("/api/commit"), {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });

  if (isStaticMode()) {
    const rows = data.tables.puzzle_state;
    const idx = rows.findIndex((r) => r.puzzle_id === puzzle.id);
    rows[idx < 0 ? rows.length : idx] = state;
    if (firstLifetime) {
      const m = data.tables.meta.find((r) => r.key === "user_rating");
      if (m) m.value = String(after);
      else data.tables.meta.push({ key: "user_rating", value: String(after) });
    }
  }
  if (firstLifetime && typeof window !== "undefined") {
    window.CTP.rating = res.rating_after;
  }
  return {
    recorded: true,
    state,
    rating_before: before,
    rating_after: firstLifetime ? res.rating_after : before,
    delta: firstLifetime ? res.delta : 0,
  };
}

export async function completePhase1Example(chapterKey, exampleId) {
  const learn_row = { chapter_key: chapterKey, example_id: exampleId, completed_at: nowIso() };
  if (isStaticMode()) {
    await ensureStores("phase0_learn_progress");
    await commitPrepared({ learn_row });
    data.tables.phase0_learn_progress.push(learn_row);
  } else {
    await fetchJson(appUrl("/api/commit"), {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ learn_row }),
    });
  }
}

export async function exportProgress() {
  if (isStaticMode()) return snapshot();
  return fetchJson(appUrl("/api/export"));
}

export async function importProgress(payload) {
  if (isStaticMode()) {
    await replaceDatabase(payload, normalizePack);
    return { ok: true };
  }
  return fetchJson(appUrl("/api/import"), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export async function resetProgress() {
  if (isStaticMode()) {
    await erase();
    return { ok: true };
  }
  return fetchJson(appUrl("/api/reset"), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ confirm: "RESET" }),
  });
}
