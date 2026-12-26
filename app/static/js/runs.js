import { HISTORY_CAP, parseSetNo } from "./packs.js";

// One bounded document per collection, shared by FastAPI and static play.
export function collectionKey({pack, track, mode, set, trial}) {
  if (trial) return "trial:" + trial;
  if (mode) return "notebook";
  if (pack === "p2_1" || pack === "pv_0") return pack + ":" + (track || "all");
  if (set === undefined || set === null || set === "") return pack;
  const canonical = parseSetNo(set);
  if (canonical === null) throw new RangeError("Invalid set number: " + set);
  return pack + ":" + canonical;
}

export function fresh(key, title) {
  return {key, revision:0, data:{title, count:0, history:[], lifetime_ms:0}};
}

export function start(row, ids) {
  const active = row.data.active ||= {
    started_at:new Date().toISOString(), results:{}, pending:{}, resume_at:ids[0],
  };
  active.total = ids.length;
  const live = new Set(ids);
  for (const group of [active.results, active.pending]) {
    for (const id of Object.keys(group)) if (!live.has(id)) delete group[id];
  }
  if (!live.has(active.resume_at) || active.results[active.resume_at])
    active.resume_at = ids.find(id => !active.results[id]);
}

// Old mixed summaries cannot identify which milliseconds came from clean solves.
function correctTime(r) {
  if (!r.solved) return 0;
  if (Number.isFinite(r.correct_ms)) return r.correct_ms;
  if (r.solved === r.total) return r.elapsed_ms;
  return r.correct_ms ?? null;
}

export function perCorrect(r) {
  const ms = correctTime(r);
  return !r.solved || ms == null ? "—" : (ms / r.solved / 1000).toFixed(1) + "s";
}

export function totals(active) {
  const results = Object.values(active.results);
  const times = results.map(correctTime);
  return {
    correct_ms:times.includes(null) ? null : times.reduce((sum,t) => sum + t, 0),
    completed:results.reduce((n,r) => n + r.total, 0),
    solved:results.reduce((n,r) => n + r.solved, 0),
    elapsed_ms:results.reduce((n,r) => n + r.elapsed_ms, 0)
      + Object.values(active.pending).reduce((n,t) => n + t, 0),
  };
}

function archive(data) {
  const active = data.active;
  const {completed, solved, elapsed_ms, correct_ms} = totals(active);
  const summary = {number:++data.count, total:completed, solved, elapsed_ms, correct_ms,
    started_at:active.started_at, completed_at:new Date().toISOString()};
  data.history.push(summary);
  if (data.history.length > HISTORY_CAP) data.history.splice(3, 1);
  if (solved && correct_ms != null)
    data.best_per_correct_ms = Math.min(data.best_per_correct_ms ?? Infinity, correct_ms / solved);
  delete data.fastest_ms;
  data.best_accuracy = Math.max(data.best_accuracy || 0, solved / completed);
  delete data.active;
  return summary;
}

export function startPack(row, setCount, started_at = new Date().toISOString()) {
  if (row.data.active) throw Error("This pack run has already started.");
  row.data.active = {started_at, results:{}, pending:{}, total:setCount};
  row.data.updated_at = started_at;
}

export function packNumber(parent) {
  if (!parent || (parent.data.count && !parent.data.active)) return null;
  return parent.data.count + 1;
}

// Frozen sets take precedence over any independent replay of the same set.
export function packProgress(key, rows) {
  const parent = rows.find(r => r.key === key);
  if (parent?.data.count && !parent.data.active) return null;
  const number = (parent?.data.count || 0) + 1;
  const frozen = parent?.data.active?.results || {};
  const results = {...frozen};
  let partial = 0;
  for (const row of rows) {
    if (!row.key.startsWith(key + ":")) continue;
    const rawSet = row.key.slice(key.length + 1);
    const setNo = parseSetNo(rawSet);
    if (setNo === null || String(setNo) !== rawSet) continue;
    const set = String(setNo);
    const a = row.data.active;
    if (!a || frozen[set] || (a.pack_run ?? 1) !== number) continue;
    const t = totals(a);
    if (!t.completed && !t.elapsed_ms) continue;
    results[set] = {...t, total:t.completed};
    partial++;
  }
  return {...totals({results,pending:{}}), number, partial, sets:Object.keys(frozen).length};
}

// Build a proposed atomic write. The caller adopts it only after validation and commit.
export function project({row, parent, ids, set, setCount, free}, id, elapsed, delta, outcome) {
  const next = structuredClone(row);
  const changes = [next];
  const data = next.data;
  const active = data.active;
  data.updated_at = new Date().toISOString();
  if (!row.key.startsWith("trial:")) data.lifetime_ms += delta;
  if (free || !active || active.results[id]) return changes;
  active.resume_at = id;
  active.pending[id] = elapsed;
  if (!outcome) return changes;
  delete active.pending[id];
  active.results[id] = {total:1, solved:Number(outcome === "solved"), elapsed_ms:elapsed};
  const i = ids.indexOf(id);
  active.resume_at = [...ids.slice(i+1), ...ids.slice(0,i)].find(pid => !active.results[pid]);
  if (active.resume_at) return changes;
  const result = archive(data);
  const cycle = packNumber(parent);
  const canonicalSet = set == null || set === "" ? null : parseSetNo(set);
  const setKey = canonicalSet === null ? null : String(canonicalSet);
  if (cycle && setKey && (active.pack_run ?? 1) === cycle && !parent.data.active?.results[setKey]) {
    const aggregate = structuredClone(parent);
    const pack = aggregate.data;
    if (!pack.active) startPack(aggregate, setCount, result.started_at);
    pack.active.results[setKey] = result;
    pack.updated_at = data.updated_at;
    let complete = Number.isInteger(setCount) && setCount > 0;
    for (let n = 1; complete && n <= setCount; n++) {
      if (!Object.hasOwn(pack.active.results, String(n))) complete = false;
    }
    if (complete) archive(pack);
    changes.push(aggregate);
  }
  return changes;
}

export function duration(ms) {
  const seconds = Math.round(ms/1000);
  return Math.floor(seconds/60) + ":" + String(seconds%60).padStart(2,"0");
}

export function describe(result) {
  return result.solved + "/" + result.total + " solved · " +
    Math.round(result.solved / result.total * 100) + "% · " + perCorrect(result) + " per correct";
}

export function bests(d) {
  const time = d.best_per_correct_ms == null ? "—" : (d.best_per_correct_ms / 1000).toFixed(1) + "s";
  return "Best solve rate " + Math.round(d.best_accuracy * 100) + "% · Best time per correct " + time;
}

// Presentation helpers. Combine numerators before dividing, including partial sets.
export function runSummary(data) {
  if (!data?.active) return data?.history.at(-1);
  const t = totals(data.active);
  return {...t, total:t.completed};
}

export function combine(results) {
  const rows = results.filter(Boolean);
  const t = totals({results:rows, pending:{}});
  return {...t, total:t.completed};
}

export function accuracy(r) {
  return r?.total ? r.solved / r.total : null;
}

export function outcomes(rows, first = false) {
  const field = first ? "first_result" : "status";
  const time = first ? "first_time_ms" : "latest_time_ms";
  const played = rows.filter(r => r[field]);
  const clean = played.filter(r => r[field] === "solved");
  const known = clean.every(r => Number.isFinite(r[time]));
  return {total:played.length, solved:clean.length,
    correct_ms:known ? clean.reduce((sum,r) => sum+r[time],0) : null};
}

export function groupSetsByRange(sets) {
  const ranges = [];
  for (let i=0; i<sets.length; i+=20) ranges.push(sets.slice(i,i+20));
  return ranges;
}
