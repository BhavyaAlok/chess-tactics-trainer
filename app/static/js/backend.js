/**
 * Dual-mode backend adapter: talks to FastAPI in dev mode, or executes the
 * same puzzle rules, Elo and run progression, and JSON import/export cleanly
 * in the browser for static GitHub Pages builds.
 */
import { openDatabase, snapshot, replaceDatabase, erase, commit, saveExample } from "./database.js";
import {
  analysisLinks,
  matchesFilter,
  orderPackEntries,
  projectDeckItem,
  publicPuzzle,
  puzzleHint,
  puzzleSolution,
  ratingChange,
  selectMistakeStates,
  validateMove,
} from "./engine.js";
import {
  ALL_PACKS,
  MIXED_VIEW,
  MODE_TITLES,
  PACK_TITLES,
  SET_PACKS,
  START_RATING,
  normalizePack,
  setLabel as packSetLabel,
} from "./packs.js";

export const setLabel = packSetLabel;

let data;
if (isStaticMode()) {
  try {
    await openDatabase(normalizePack);
    const page = document.body.dataset.page;
    const stores = ["meta"];
    if (
      document.getElementById("trainer") ||
      document.getElementById("visualize-payload") ||
      page === "phase1" && !document.getElementById("training-view")
    )
      stores.push("puzzle_state");
    if (page === "phase1" && !document.getElementById("training-view")) stores.push("phase0_learn_progress");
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
let phase0Promise = null;
const packPromises = new Map();
const puzzleCache = new Map();

export function basePath() {
  return String(window.CTP?.basePath || "").replace(/\/+$/, "");
}

export function isStaticMode() {
  return typeof window !== "undefined" && Boolean(window.CTP?.staticMode);
}

export function appUrl(path) {
  const clean = path.startsWith("/") ? path : `/${path}`;
  return `${basePath()}${clean}`;
}

function nowIso(offsetDays = 0) {
  const d = new Date(Date.now() + offsetDays * 86400 * 1000);
  return d.toISOString().replace(/\.\d{3}Z$/, "+00:00");
}

function getUserRating(data) {
  const row = data.tables.meta.find((r) => r.key === "user_rating");
  const parsed = row ? Number.parseInt(row.value, 10) : NaN;
  return Number.isFinite(parsed) ? parsed : START_RATING;
}

async function fetchStaticJson(relPath) {
  const ver = typeof window !== "undefined" ? window.CTP?.assetVersion : "";
  const url = appUrl(relPath) + (ver ? `?v=${encodeURIComponent(ver)}` : "");
  const res = await fetch(url);
  if (!res.ok) throw new Error(`Failed to load ${relPath}`);
  return res.json();
}

export async function loadStaticMeta() {
  if (!metaPromise) metaPromise = fetchStaticJson("/data/meta.json");
  return metaPromise;
}

async function loadStaticPack(pack) {
  if (!packPromises.has(pack)) {
    packPromises.set(pack, fetchStaticJson(`/data/packs/${pack}.json`));
  }
  return packPromises.get(pack);
}

async function loadPhase1Chapters() {
  if (!phase0Promise) {
    phase0Promise = fetchStaticJson("/data/phase1_chapters.json");
  }
  return phase0Promise;
}

async function findPuzzle(puzzleId) {
  if (puzzleCache.has(puzzleId)) return puzzleCache.get(puzzleId);
  await ensureStores("puzzle_state");
  const store = data;
  const state = store.tables.puzzle_state.find((s) => s.puzzle_id === puzzleId);
  const candidates = state?.pack
    ? [normalizePack(state.pack), ...ALL_PACKS]
    : ALL_PACKS;
  const tried = new Set();
  for (const pack of candidates) {
    if (tried.has(pack) || !(await loadStaticMeta()).pack_meta[pack]) continue;
    tried.add(pack);
    try {
      const data = await loadStaticPack(pack);
      const found = (data.entries || []).find((p) => p.id === puzzleId);
      if (found) {
        puzzleCache.set(puzzleId, found);
        return found;
      }
    } catch {
      // Optional pack not built into static bundle
    }
  }
  return null;
}

async function findPhase1Example(exampleId) {
  const chapters = await loadPhase1Chapters();
  for (const ch of Object.values(chapters)) {
    const found = (ch.examples || []).find((ex) => ex.id === exampleId);
    if (found) return { ...found, track: ch.track };
  }
  return null;
}

async function recordCompletion(puzzle, body, clean) {
  await ensureStores("puzzle_state", "meta");
  const recorded = await commit(body.changes, body.practice_only ? null : {
    puzzle, clean, elapsed:body.elapsed_ms || 0, now:nowIso(),
    rate: before => ratingChange(before, puzzle.rating, puzzle.pack, clean).delta,
  });
  if (recorded.state) {
    const rows = data.tables.puzzle_state;
    const i = rows.findIndex(r => r.puzzle_id === puzzle.id);
    rows[i < 0 ? rows.length : i] = recorded.state;
    window.CTP.rating = recorded.rating_after;
  }
  return recorded;
}

async function markPhase1Example(chapter_key, example_id) {
  await ensureStores("phase0_learn_progress");
  const row = {chapter_key, example_id, completed_at:nowIso()};
  await saveExample(row);
  data.tables.phase0_learn_progress.push(row);
}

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

async function handleStaticDeck(params) {
  await ensureStores("puzzle_state");
  const store = data;
  const states = new Map(store.tables.puzzle_state.map((s) => [s.puzzle_id, s]));
  let pack = normalizePack(params.get("pack") || null);
  const track = params.get("track") || null;
  const filter = params.get("filter") || "all";
  const mode = params.get("mode") || null;
  const setParam = params.get("set") || null;

  let entries = [];
  let title = "";
  let meta = {};
  if (mode === "mistakes") {
    title = MODE_TITLES.mistakes;
    const { puzzles } = await fetchStaticJson("/data/training.json");
    const sourceRows = selectMistakeStates(store.tables.puzzle_state, {
      catalogPuzzles: puzzles,
      pack,
      track,
    });
    for (const row of sourceRows) {
      const p = await findPuzzle(row.puzzle_id);
      if (p) entries.push(p);
    }
    pack = null;
  } else {
    if (!pack) throw new Error("unknown pack");
    const [packData, siteMeta] = await Promise.all([loadStaticPack(pack), loadStaticMeta()]);
    entries = packData.entries || [];
    if (SET_PACKS.has(pack)) {
      entries = orderPackEntries(pack, entries, { setNo: setParam });
      if (!entries.length) throw new Error("unknown set");
      const canonical = entries[0]?.set_index || 1;
      title = `${PACK_TITLES[pack] || pack} · ${setLabel(pack, canonical)}`;
    } else if (pack === "p2_1" && track === "all") {
      entries = orderPackEntries(pack, entries, { track });
      title = "All Thematic Practice";
    } else if (pack === "p2_1" && track) {
      entries = orderPackEntries(pack, entries, { track });
      if (!entries.length) throw new Error("unknown track");
      const label = siteMeta.track_labels?.[track] || track;
      title = label;
    } else {
      title = PACK_TITLES[pack] || pack;
    }
    meta = siteMeta.pack_meta?.[pack] || packData.meta || {};
  }

  const visiblePack = pack || MIXED_VIEW;
  const items = [];
  for (const entry of entries) {
    const state = states.get(entry.id) || null;
    if (!mode && !matchesFilter(state, filter)) continue;
    puzzleCache.set(entry.id, entry);
    items.push(projectDeckItem(entry, items.length, state, visiblePack));
  }

  return { pack, track, mode, filter, title, count: items.length, total: entries.length, meta, items };
}

async function staticRequest(path, options = {}) {
  const url = new URL(path, "https://ctp.local");
  const pathname = url.pathname;
  const method = (options.method || "GET").toUpperCase();
  const body = options.body ? JSON.parse(options.body) : {};

  if (pathname === "/api/training") {
    const stores = ["meta", "collections", "puzzle_state", "phase0_learn_progress"];
    if (url.searchParams.get("history") === "1") stores.push("rating_history");
    const [catalog, {tables}] = await Promise.all([
      fetchStaticJson("/data/training.json"), snapshot(stores)
    ]);
    return {catalog, tables};
  }
  if (pathname === "/api/trial-pools") {
    return fetchStaticJson("/data/trial-pools.json");
  }
  if (pathname === "/api/deck" && method === "GET") {
    return handleStaticDeck(url.searchParams);
  }
  if (pathname.startsWith("/api/puzzle/") && method === "GET") {
    const puzzleId = decodeURIComponent(pathname.slice("/api/puzzle/".length));
    const puzzle = await findPuzzle(puzzleId);
    if (!puzzle) throw new Error("unknown puzzle");
    await ensureStores("puzzle_state");
    const store = data;
    const state = store.tables.puzzle_state.find((s) => s.puzzle_id === puzzleId) || null;
    return {
      puzzle: publicPuzzle(puzzle, false),
      state,
    };
  }
  if (pathname === "/api/attempt" && method === "POST") {
    const puzzle = await findPuzzle(body.puzzle_id);
    if (!puzzle) throw new Error("unknown puzzle");
    const validation = validateMove(puzzle, body.uci, body.ply || 0);
    const response = { validation, recorded: null };
    if (validation.correct && validation.solved) {
      const firstTry = (body.wrong_moves || 0) === 0 && (body.hints || 0) === 0;
      const recorded = await recordCompletion(puzzle, body, firstTry);
      Object.assign(response, {
        recorded,
        themes: [...(puzzle.themes || [])].sort(),
        rating: puzzle.rating,
        first_try: firstTry,
        mate_in: mateIn(puzzle.themes || []),
        note_after: puzzle.note_after || "",
      });
    }
    return response;
  }
  if (pathname === "/api/finish" && method === "POST") {
    const puzzle = await findPuzzle(body.puzzle_id);
    if (!puzzle) throw new Error("unknown puzzle");
    const result = body.result || "revealed";
    if (result === "skipped" && (body.wrong_moves || 0) === 0 && (body.hints || 0) === 0) {
      return { recorded: null, themes: [...(puzzle.themes || [])].sort() };
    }
    const recorded = await recordCompletion(puzzle, body, false);
    return {
      recorded,
      themes: [...(puzzle.themes || [])].sort(),
      rating: puzzle.rating,
      note_after: puzzle.note_after || "",
    };
  }
  if (pathname === "/api/hint" && method === "GET") {
    const puzzle = await findPuzzle(url.searchParams.get("puzzle_id"));
    if (!puzzle) throw new Error("unknown puzzle");
    return puzzleHint(puzzle, Number.parseInt(url.searchParams.get("ply") || "0", 10));
  }
  if (pathname === "/api/solution" && method === "GET") {
    const puzzle = await findPuzzle(url.searchParams.get("puzzle_id"));
    if (!puzzle) throw new Error("unknown puzzle");
    const moves = puzzleSolution(puzzle, Number.parseInt(url.searchParams.get("ply") || "0", 10));
    return { moves };
  }
  if (pathname === "/api/analysis" && method === "GET") {
    const puzzle = await findPuzzle(url.searchParams.get("puzzle_id"));
    if (!puzzle) throw new Error("unknown puzzle");
    return analysisLinks(puzzle, Number.parseInt(url.searchParams.get("ply") || "0", 10));
  }
  if (pathname === "/api/collections") {
    if (method === "POST") return commit(body);
    return (await snapshot(["collections"])).tables.collections;
  }
  if (pathname === "/api/export") return snapshot();
  if (pathname === "/api/phase1/attempt" && method === "POST") {
    const ex = await findPhase1Example(body.example_id);
    if (!ex) throw new Error("unknown Phase 1 example");
    const validation = validateMove(ex, body.uci, body.ply || 0);
    const response = { validation, completed: false };
    if (validation.correct && validation.solved) {
      await markPhase1Example(ex.track, ex.id);
      Object.assign(response, {
        completed: true,
        arrows: ex.arrows || [],
        markers: ex.markers || [],
        explanation: ex.explanation || "",
        themes: ex.themes || [],
        rating: ex.rating,
      });
    }
    return response;
  }
  if (pathname === "/api/phase1/hint" && method === "GET") {
    const ex = await findPhase1Example(url.searchParams.get("example_id"));
    if (!ex) throw new Error("unknown Phase 1 example");
    const h = puzzleHint(ex, Number.parseInt(url.searchParams.get("ply") || "0", 10));
    h.markers = ex.markers || [];
    return h;
  }
  if (pathname === "/api/phase1/solution" && method === "GET") {
    const ex = await findPhase1Example(url.searchParams.get("example_id"));
    if (!ex) throw new Error("unknown Phase 1 example");
    const moves = puzzleSolution(ex, Number.parseInt(url.searchParams.get("ply") || "0", 10));
    await markPhase1Example(ex.track, ex.id);
    return {
      moves,
      arrows: ex.arrows || [],
      markers: ex.markers || [],
      explanation: ex.explanation || "",
    };
  }
  if (pathname === "/api/import" && method === "POST") {
    await replaceDatabase(body, normalizePack);
    return {ok:true};
  }
  if (pathname === "/api/reset" && method === "POST") {
    if (body.confirm !== "RESET") throw new Error("confirmation required");
    await erase();
    return {ok:true};
  }
  throw new Error(`Unsupported static endpoint: ${method} ${pathname}`);
}

export async function apiJson(path, options = {}) {
  if (isStaticMode()) {
    return staticRequest(path, options);
  }
  const res = await fetch(appUrl(path), options);
  const payload = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(payload.detail || `Request failed (${res.status})`);
  }
  return payload;
}
