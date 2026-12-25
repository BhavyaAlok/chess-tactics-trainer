// One bounded document per collection, shared by FastAPI and static play.
export function collectionKey({pack, track, mode, set, trial}) {
  if (trial) return "trial:" + trial;
  if (mode) return "notebook";
  if (pack === "p2_1") return pack + ":" + (track || "all");
  return set ? pack + ":" + set : pack;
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

export function totals(active) {
  const results = Object.values(active.results);
  return {
    completed:results.reduce((n,r) => n + r.total, 0),
    solved:results.reduce((n,r) => n + r.solved, 0),
    elapsed_ms:results.reduce((n,r) => n + r.elapsed_ms, 0)
      + Object.values(active.pending).reduce((n,t) => n + t, 0),
  };
}

function archive(data) {
  const active = data.active;
  const {completed, solved, elapsed_ms} = totals(active);
  const summary = {number:++data.count, total:completed, solved, elapsed_ms,
    started_at:active.started_at, completed_at:new Date().toISOString()};
  data.history.push(summary);
  if (data.history.length > 7) data.history.splice(3, 1);
  data.fastest_ms = Math.min(data.fastest_ms ?? Infinity, elapsed_ms);
  data.best_accuracy = Math.max(data.best_accuracy || 0, solved / completed);
  delete data.active;
  return summary;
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
  if (parent && !parent.data.active?.results[set]) {
    const aggregate = structuredClone(parent);
    const pack = aggregate.data;
    pack.active ||= {started_at:result.started_at, results:{}, pending:{}, total:setCount};
    pack.active.results[set] = result;
    pack.updated_at = data.updated_at;
    if (Object.keys(pack.active.results).length === setCount) archive(pack);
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
    Math.round(result.solved / result.total * 100) + "% · " + duration(result.elapsed_ms);
}
