import { HISTORY_CAP, START_RATING, isRated } from "./packs.js";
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

async function recoverExit() {
  const raw = localStorage.getItem(exitKey());
  if (!raw) return;
  const event = JSON.parse(raw);
  await transaction(["collections"], "readwrite", async table => {
    const store = table("collections");
    const row = await request(store.get(event.key));
    if (!row || row.revision !== event.revision) return;
    const [next] = project({row,free:event.free}, event.id, event.elapsed, event.delta, null);
    next.revision++;
    store.put(next);
  });
  if (localStorage.getItem(exitKey()) === raw) localStorage.removeItem(exitKey());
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

export async function replaceDatabase(payload, normalize, onlyEmpty = false) {
  if (![1,2].includes(payload?.version) || !Array.isArray(payload.tables?.puzzle_state))
    throw Error("Invalid backup or unsupported version");
  const data = payload.version === 1 ? migrate(payload.tables) : payload.tables;
  for (const name of names) if (!Array.isArray(data[name])) throw Error("Missing " + name);
  for (const r of data.puzzle_state) {
    if (!r.puzzle_id || !r.pack || !r.last_played_at || !["solved","failed"].includes(r.status)
        || ![0,1,2].includes(r.recovery_count) || !Number.isInteger(r.times_failed))
      throw Error("Invalid puzzle record");
    r.pack = normalize(r.pack);
  }
  for (const r of data.collections) {
    const d = r.data;
    const validResult = v => ["solved","total","elapsed_ms"].every(k => Number.isInteger(v?.[k]));
    if (!d || typeof r.key !== "string" || !Number.isInteger(r.revision) || r.revision < 0 ||
        typeof d.title !== "string" || !Number.isInteger(d.lifetime_ms) || d.lifetime_ms < 0 ||
        !Number.isInteger(d.count) || !Array.isArray(d.history) || d.history.length !== Math.min(HISTORY_CAP,d.count) ||
        d.history.some(v => !validResult(v) || typeof v.completed_at !== "string" || !Number.isInteger(v.number)))
      throw Error("Invalid collection");
    const a = d.active;
    if (a && (!Number.isInteger(a.total) || !a.pending || !a.results ||
        !Object.values(a.results).every(validResult) ||
        !Object.values(a.pending).every(t => Number.isInteger(t) && t >= 0)))
      throw Error("Invalid active run");
  }
  for (const r of data.meta)
    if (typeof r.value !== "string" || (["extra_ms","user_rating"].includes(r.key) && !/^\d+$/.test(r.value)))
      throw Error("Invalid progress settings");
  for (const r of data.rating_history)
    if (!Number.isInteger(r.rating) || !Number.isInteger(r.delta) || typeof r.created_at !== "string")
      throw Error("Invalid rating history");
  for (const r of data.phase0_learn_progress)
    if (!r.chapter_key || !r.example_id || !r.completed_at) throw Error("Invalid learning history");
  const replaced = await transaction(names, "readwrite", async table => {
    if (onlyEmpty && (await Promise.all(names.map(n => request(table(n).count())))).some(Boolean))
      return false;
    for (const name of names) {
      table(name).clear();
      for (const row of data[name]) table(name).add(row);
    }
    return true;
  });
  return replaced;
}

export async function erase() {
  await transaction(names, "readwrite", table => names.forEach(n => table(n).clear()));
  localStorage.removeItem(legacyKey);
  localStorage.removeItem(exitKey());
}

export function saveExample(row) {
  return transaction(["phase0_learn_progress"], "readwrite", table => {
    table("phase0_learn_progress").put(row);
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
    const failures = old?.times_failed || 0;
    const status = clean ? "solved" : "failed";
    const state = {
      puzzle_id:puzzle.id, pack:puzzle.pack, track:puzzle.track ?? null, status,
      first_result:old ? old.first_result : status,
      first_time_ms:old ? old.first_time_ms : elapsed, latest_time_ms:elapsed,
      last_played_at:now, last_solved_at:clean ? now : old?.last_solved_at ?? null,
      times_failed:failures + Number(!clean),
      recovery_count:clean && failures ? Math.min(2, old.recovery_count + 1) : 0,
    };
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
