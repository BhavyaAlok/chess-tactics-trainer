import { HISTORY_CAP, START_RATING, isRated } from "./packs.js";
import { nextPuzzleState } from "./engine.js";
import { project } from "./runs.js";

// Browser persistence. No live database changes until an entire transaction commits.
const keys = {
  puzzle_state: "puzzle_id", collections: "key", meta: "key",
  rating_history: "id", phase0_learn_progress: ["chapter_key", "example_id"],
};
const names = Object.keys(keys);
let db;
const legacyKey = "ctp.progress.v1";

function request(req) {
  return new Promise((resolve, reject) => {
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error);
  });
}

async function transaction(stores, mode, work) {
  const tx = db.transaction(stores, mode);
  const done = new Promise((resolve, reject) => {
    tx.oncomplete = resolve;
    tx.onabort = () => reject(tx.error || Error("Save cancelled"));
  });
  const table = name => tx.objectStore(name);
  try {
    const result = await work(table);
    await done;
    return result;
  } catch (error) {
    try { tx.abort(); } catch { /* already aborted */ }
    await done.catch(() => {});
    throw error;
  }
}

function migrate(t) {
  const history = new Map();
  for (const a of [...(t.attempts || [])].sort((a,b) => a.id - b.id)) {
    if (!history.has(a.puzzle_id)) history.set(a.puzzle_id, []);
    history.get(a.puzzle_id).push(a);
  }
  let total = 0;
  const puzzle_state = t.puzzle_state.map(old => {
    const events = history.get(old.puzzle_id) || [];
    const result = a => a.result === "solved" ? "solved" : "failed";
    const time = a => a.time_ms ?? a.elapsed_ms ?? null;
    const single = old.attempts === 1;
    const status = events.length ? result(events.at(-1)) :
      (old.last_result ? old.last_result === "solved" : old.solved) ? "solved" : "failed";
    let failures = 0, recovery = 0, last = old.solved_at || old.first_solved_at || null;
    for (const a of events) {
      if (result(a) === "failed") { failures++; recovery = 0; }
      else {
        last = a.created_at;
        if (failures) recovery = Math.min(2, recovery + 1);
      }
    }
    total += old.total_time_ms || 0;
    const duration = single ? old.total_time_ms ?? null : null;
    return {
      puzzle_id: old.puzzle_id, pack: old.pack, track: old.track ?? null, status,
      first_result: events.length ? result(events[0]) : single ? status : null,
      first_time_ms: events.length ? time(events[0]) : duration,
      latest_time_ms: events.length ? time(events.at(-1)) : duration,
      times_failed: Math.max(failures, old.wrong || 0, Number(status === "failed")),
      last_solved_at: status === "solved" ? old.last_seen_at : last,
      last_played_at: old.last_seen_at, recovery_count: recovery,
    };
  });
  return {puzzle_state, collections: [], meta: [...(t.meta || []), {key:"extra_ms", value:String(total)}],
    rating_history:t.rating_history || [], phase0_learn_progress:t.phase0_learn_progress || []};
}

// A navigation may cancel an asynchronous IDB transaction. Only the timer delta
// needs a synchronous fallback. Never replay a score or overwrite a newer revision.
const exitKey = () => "ctp.exit:" + window.CTP.basePath;

export function rememberExit(row, id, elapsed, saved, free) {
  if (!db || !row || !id || elapsed <= saved) return;
  const {key, revision} = row;
  try {
    localStorage.setItem(exitKey(), JSON.stringify({
      key, revision, id, elapsed, delta:elapsed-saved, free,
    }));
  } catch { /* normal checkpoint remains available when localStorage is full */ }
}

function clearExitRecord() {
  if (typeof localStorage === "undefined") return;
  try {
    localStorage.removeItem(exitKey());
  } catch { /* ignore storage restrictions */ }
}

async function recoverExit() {
  const raw = localStorage.getItem(exitKey());
  if (!raw) return;
  let event;
  try {
    event = JSON.parse(raw);
  } catch {
    clearExitRecord();
    return;
  }
  if (!event || typeof event.key !== "string" || !Number.isInteger(event.revision) ||
      typeof event.id !== "string" || !Number.isInteger(event.elapsed) ||
      !Number.isInteger(event.delta) || event.delta <= 0) {
    clearExitRecord();
    return;
  }
  await transaction(["collections"], "readwrite", async table => {
    const store = table("collections");
    const row = await request(store.get(event.key));
    if (!row || row.revision !== event.revision) return;
    const [next] = project({row,free:event.free}, event.id, event.elapsed, event.delta, null);
    next.revision++;
    store.put(next);
  });
  if (localStorage.getItem(exitKey()) === raw) clearExitRecord();
}

export async function openDatabase(normalize) {
  const open = indexedDB.open("ctp.training" + (window.CTP.basePath || ""), 1);
  open.onupgradeneeded = () => {
    for (const name of names) open.result.createObjectStore(name, {
      keyPath:keys[name], autoIncrement:name === "rating_history",
    });
  };
  open.onblocked = () => window.toast("Close other trainer tabs to upgrade progress.", true);
  db = await request(open);
  db.onversionchange = () => { db.close(); window.toast("Trainer updated. Reload this tab.", true); };
  await recoverExit();
  const raw = localStorage.getItem(legacyKey);
  if (raw) {
    const payload = JSON.parse(raw);
    const imported = await replaceDatabase(payload, normalize, true);
    // Successful commit is the migration boundary. Never remove unreadable data.
    if (imported) localStorage.removeItem(legacyKey);
    else window.toast("Using existing IndexedDB progress. A separate legacy copy remains in this browser.", true);
  }
}

export async function snapshot(stores = names) {
  return transaction(stores, "readonly", async table => {
    const rows = await Promise.all(stores.map(name => request(table(name).getAll())));
    return {version:2, exported_at:new Date().toISOString(),
      tables:Object.fromEntries(stores.map((name,i) => [name, rows[i]]))};
  });
}

const isPlainObject = v => v !== null && typeof v === "object" && !Array.isArray(v);
const isNonNegInt = v => Number.isInteger(v) && v >= 0;
const isValidIso = v => typeof v === "string" && v.length > 0 && !Number.isNaN(Date.parse(v));

function assertUniqueKey(seen, key, label) {
  if (seen.has(key)) throw Error(`Duplicate ${label}`);
  seen.add(key);
}

// Pure validation for v1/v2 backup payloads. Throws before any store is cleared.
export function validateBackupPayload(payload, normalize = x => x) {
  if (!isPlainObject(payload) || ![1, 2].includes(payload.version) || !isPlainObject(payload.tables))
    throw Error("Invalid backup or unsupported version");
  const allowed = payload.version === 1 ? [...names, "attempts", "sessions"] : names;
  for (const key of Object.keys(payload.tables)) {
    if (!allowed.includes(key)) throw Error("Unknown backup table: " + key);
  }
  if (!Array.isArray(payload.tables.puzzle_state))
    throw Error("Invalid backup or unsupported version");
  const raw = payload.version === 1 ? migrate(payload.tables) : payload.tables;
  const data = {};
  for (const name of names) {
    if (!Array.isArray(raw[name])) throw Error("Missing " + name);
    data[name] = raw[name].map(r => structuredClone(r));
  }
  const validResult = v =>
    isPlainObject(v) &&
    isNonNegInt(v.total) &&
    isNonNegInt(v.solved) &&
    v.solved <= v.total &&
    isNonNegInt(v.elapsed_ms) &&
    (v.correct_ms === undefined || v.correct_ms === null || isNonNegInt(v.correct_ms));

  const seenPuzzles = new Set();
  for (const r of data.puzzle_state) {
    if (!isPlainObject(r) || typeof r.puzzle_id !== "string" || !r.puzzle_id ||
        typeof r.pack !== "string" || !r.pack || !isValidIso(r.last_played_at) ||
        !["solved", "failed"].includes(r.status) ||
        ![0, 1, 2].includes(r.recovery_count) || !isNonNegInt(r.times_failed) ||
        (r.first_time_ms !== undefined && r.first_time_ms !== null && !isNonNegInt(r.first_time_ms)) ||
        (r.latest_time_ms !== undefined && r.latest_time_ms !== null && !isNonNegInt(r.latest_time_ms)))
      throw Error("Invalid puzzle record");
    assertUniqueKey(seenPuzzles, r.puzzle_id, "puzzle record");
    r.pack = normalize(r.pack);
  }
  const seenCollections = new Set();
  for (const r of data.collections) {
    if (!isPlainObject(r) || !isPlainObject(r.data)) throw Error("Invalid collection");
    const d = r.data;
    if (typeof r.key !== "string" || !r.key || !isNonNegInt(r.revision) ||
        typeof d.title !== "string" || !isNonNegInt(d.lifetime_ms) ||
        !isNonNegInt(d.count) || !Array.isArray(d.history) ||
        d.history.length !== Math.min(HISTORY_CAP, d.count) ||
        d.history.some(v => !validResult(v) || !isValidIso(v.completed_at) || !isNonNegInt(v.number)))
      throw Error("Invalid collection");
    assertUniqueKey(seenCollections, r.key, "collection");
    const a = d.active;
    if (a !== undefined) {
      if (!isPlainObject(a) || !isNonNegInt(a.total) ||
          !isPlainObject(a.pending) || !isPlainObject(a.results) ||
          !Object.values(a.results).every(validResult) ||
          !Object.values(a.pending).every(isNonNegInt))
        throw Error("Invalid active run");
    }
  }
  const seenMeta = new Set();
  for (const r of data.meta) {
    if (!isPlainObject(r) || typeof r.key !== "string" || !r.key || typeof r.value !== "string" ||
        (["extra_ms", "user_rating"].includes(r.key) && !/^\d+$/.test(r.value)))
      throw Error("Invalid progress settings");
    assertUniqueKey(seenMeta, r.key, "progress setting");
  }
  const seenRatings = new Set();
  for (const r of data.rating_history) {
    if (!isPlainObject(r) || !Number.isInteger(r.rating) || !Number.isInteger(r.delta) ||
        !isValidIso(r.created_at))
      throw Error("Invalid rating history");
    if (r.id !== undefined) assertUniqueKey(seenRatings, r.id, "rating history entry");
  }
  const seenLearn = new Set();
  for (const r of data.phase0_learn_progress) {
    if (!isPlainObject(r) || typeof r.chapter_key !== "string" || !r.chapter_key ||
        typeof r.example_id !== "string" || !r.example_id || !isValidIso(r.completed_at))
      throw Error("Invalid learning history");
    assertUniqueKey(seenLearn, `${r.chapter_key}\0${r.example_id}`, "learning history entry");
  }
  return data;
}

export async function replaceDatabase(payload, normalize, onlyEmpty = false) {
  const data = validateBackupPayload(payload, normalize);
  const replaced = await transaction(names, "readwrite", async table => {
    if (onlyEmpty && (await Promise.all(names.map(n => request(table(n).count())))).some(Boolean))
      return false;
    for (const name of names) {
      table(name).clear();
      for (const row of data[name]) table(name).add(row);
    }
    return true;
  });
  if (replaced) clearExitRecord();
  return replaced;
}

export async function erase() {
  await transaction(names, "readwrite", table => names.forEach(n => table(n).clear()));
  localStorage.removeItem(legacyKey);
  clearExitRecord();
}

export function saveExample(row) {
  return transaction(["phase0_learn_progress"], "readwrite", table => {
    table("phase0_learn_progress").put(row);
  });
}

export function readOutcomeInput(id) {
  return transaction(["puzzle_state", "meta"], "readonly", async table => {
    const state = await request(table("puzzle_state").get(id));
    const rating = await request(table("meta").get("user_rating"));
    return {state: state ?? null, rating: Number(rating?.value || START_RATING)};
  });
}

// Puzzle rows contain only scalar fields. Imported rows may have a different key order.
function sameState(current, expected) {
  if (!current || !expected) return current === expected;
  const keys = Object.keys(current);
  return keys.length === Object.keys(expected).length &&
    keys.every(key => current[key] === expected[key]);
}

export async function commitPrepared({
  changes = [],
  puzzle_state = null,
  expected_state = null,
  expected_rating = null,
  rating_after = null,
  rating_delta = null,
  puzzle_rating = null,
  now = null,
  learn_row = null,
} = {}) {
  const hasRating = rating_after !== null || rating_delta !== null || expected_rating !== null;
  const stores = ["collections"];
  if (puzzle_state) stores.push("puzzle_state");
  if (hasRating) {
    stores.push("meta", "rating_history");
  }
  if (learn_row) stores.push("phase0_learn_progress");
  return transaction(stores, "readwrite", async table => {
    for (const row of changes) {
      const old = await request(table("collections").get(row.key));
      if ((old?.revision || 0) !== row.revision)
        throw Error("Progress changed in another tab. Reload to continue.");
    }
    if (puzzle_state) {
      const current = await request(table("puzzle_state").get(puzzle_state.puzzle_id));
      if (!sameState(current ?? null, expected_state))
        throw Error("Progress changed in another tab. Reload to continue.");
    }
    if (hasRating) {
      const current = Number((await request(table("meta").get("user_rating")))?.value || START_RATING);
      if (current !== expected_rating)
        throw Error("Progress changed in another tab. Reload to continue.");
    }
    for (const row of changes) {
      table("collections").put({...row, revision: row.revision + 1});
    }
    if (puzzle_state) table("puzzle_state").put(puzzle_state);
    if (hasRating) {
      table("meta").put({key: "user_rating", value: String(rating_after)});
      table("rating_history").add({
        created_at: now || puzzle_state?.last_played_at || new Date().toISOString(),
        rating: rating_after,
        delta: rating_delta,
        puzzle_id: puzzle_state?.puzzle_id ?? null,
        puzzle_rating,
      });
    }
    if (learn_row) table("phase0_learn_progress").put(learn_row);
    return {
      ok: true,
      state: puzzle_state,
      rating_after: hasRating ? rating_after : null,
      delta: hasRating ? rating_delta : 0,
    };
  });
}

export async function commit(changes, outcome) {
  const stores = outcome ? ["puzzle_state","meta","rating_history","collections"] : ["collections"];
  return transaction(stores, "readwrite", async table => {
    for (const row of changes || []) {
      const old = await request(table("collections").get(row.key));
      if ((old?.revision || 0) !== row.revision)
        throw Error("Progress changed in another tab. Reload to continue.");
      table("collections").put({...row, revision:row.revision + 1});
    }
    if (!outcome) return {};
    const {puzzle, clean, elapsed, now, rate} = outcome;
    const old = await request(table("puzzle_state").get(puzzle.id));
    const state = nextPuzzleState(old, puzzle, {clean, elapsed, now});
    table("puzzle_state").put(state);
    const before = Number((await request(table("meta").get("user_rating")))?.value || START_RATING);
    const rated = !old && isRated(puzzle.pack);
    const delta = rated ? rate(before) : 0;
    const after = Math.max(400, Math.min(3000, before + delta));
    if (rated) {
      table("meta").put({key:"user_rating", value:String(after)});
      table("rating_history").add({created_at:now, rating:after, delta,
        puzzle_id:puzzle.id, puzzle_rating:puzzle.rating});
    }
    return {state, rating_before:before, rating_after:after, delta};
  });
}
