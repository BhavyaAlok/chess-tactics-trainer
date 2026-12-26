import {apiJson} from "./backend.js";
import {PACK_TITLES, TRIAL_SET_SIZE} from "./packs.js";
import {collectionKey, fresh, start, project, totals, describe, duration, bests, packNumber} from "./runs.js";

const $ = id => document.getElementById(id);

function choose(row, parent, set) {
  const dialog = $("run-choice");
  const d = row.data;
  $("choice-title").textContent = d.title;
  $("choice-last").textContent = "Last run · " + describe(d.history.at(-1));
  $("choice-best").textContent = bests(d);
  $("choice-parent").textContent = !parent ? "" : !packNumber(parent)
    ? "This run is independent. Start a new overall run on the pack page to count future sets."
    : parent.data.active?.results[set]
    ? "This set already counts toward " + parent.data.title +
      ". Repeating it keeps the original score and time until the whole pack is complete."
    : "The first completion of this set counts toward the next unfinished pack run.";
  $("start-run").textContent = "Start run " + (d.count+1);
  dialog.showModal();
  return new Promise(resolve => dialog.addEventListener("close",
    () => resolve(dialog.returnValue === "start"), {once:true}));
}

async function trialDeck(row, deck, number) {
  const d = row.data;
  // Preserve a legacy trial already underway until the user resets it.
  if (!d.sample && (d.active || d.count)) {
    d.sample = deck.slice((number-1)*TRIAL_SET_SIZE, number*TRIAL_SET_SIZE).map(p => p.id);
    d.legacy = true;
  }
  const pool = d.legacy ? deck.map(p => p.id) : (await apiJson("/api/trial-pools"))[number-1].ids;
  const selected = new Set((d.sample || []).filter(id => pool.includes(id)));
  const remaining = pool.filter(id => !selected.has(id));
  while (selected.size < TRIAL_SET_SIZE && remaining.length) {
    const i = Math.floor(Math.random() * remaining.length);
    selected.add(remaining.splice(i,1)[0]);
  }
  if (selected.size !== TRIAL_SET_SIZE) throw Error(`This trial needs ${TRIAL_SET_SIZE} available puzzles.`);
  d.sample = [...selected];
  deck.splice(0,deck.length,...d.sample.map(id => ({id,state:"new"})));
}

export class Training {
  constructor({ api = apiJson, byId = $ } = {}) {
    this.api = api;
    this.byId = byId;
    this.visit = { id: null, replay: false, saved: 0, recorded: false };
    this.queue = Promise.resolve();
  }

  get id() { return this.visit?.id ?? null; }
  set id(v) { if (this.visit) this.visit.id = v; }
  get replay() { return Boolean(this.visit?.replay); }
  set replay(v) { if (this.visit) this.visit.replay = Boolean(v); }
  get saved() { return this.visit?.saved ?? 0; }
  set saved(v) { if (this.visit) this.visit.saved = v; }
  get recorded() { return Boolean(this.visit?.recorded); }
  set recorded(v) { if (this.visit) this.visit.recorded = Boolean(v); }

  async open(cfg, deck, title, meta, beforeRestart) {
    const rows = await this.api("/api/collections");
    const find = (key, label) => rows.find(r => r.key === key) || fresh(key, label);
    this.row = find(collectionKey(cfg), title);
    const previous = JSON.stringify(this.row.data);
    if (cfg.trial) await trialDeck(this.row, deck, cfg.trial);
    this.ids = deck.map(p => p.id);
    this.set = cfg.set;
    this.trial = cfg.trial;
    this.setCount = Number(meta.sets || 0);
    if (!cfg.mode && ["p3_2","p3_3"].includes(cfg.pack))
      this.parent = find(cfg.pack, PACK_TITLES[cfg.pack]);
    this.free = Boolean(cfg.mode);
    if (!this.free && !this.row.data.active && this.row.data.count)
      this.free = !await choose(this.row, this.parent, cfg.set);
    if (!this.free) {
      start(this.row, this.ids);
      if (this.parent) this.row.data.active.pack_run ??= packNumber(this.parent) || 0;
    }
    this.queue = Promise.resolve();
    if (!this.row.revision || previous !== JSON.stringify(this.row.data)) await this.save([this.row]);
    const restartBtn = this.byId("restart-run");
    if (restartBtn) {
      restartBtn.hidden = this.free;
      restartBtn.onclick = async () => {
        if (!confirm("Discard this incomplete run? Your previous runs and lifetime results will stay.")) return;
        await beforeRestart();
        await this.queue;
        const row = structuredClone(this.row);
        delete row.data.active;
        start(row, this.ids);
        if (this.parent) row.data.active.pack_run = packNumber(this.parent) || 0;
        await this.save([row]);
        location.reload();
      };
    }
    return this.row.data.active?.resume_at;
  }

  begin(id) {
    const active = this.row.data.active;
    const replay = this.free || !active || Boolean(active.results[id]);
    const saved = active?.pending[id] || 0;
    const visit = { id, replay, saved, recorded: false };
    this.visit = visit;
    this.render();
    if (!visit.replay && active.resume_at !== id) {
      this.enqueue(() => this.save(project(this, visit.id, visit.saved, 0, null))).catch(() => {});
    }
    return visit.saved;
  }

  render() {
    const d = this.row.data;
    const a = d.active;
    const label = this.replay ? "Free practice" : a ? "Run " + (d.count+1) : "Run complete";
    const stateEl = this.byId("run-state");
    if (stateEl) stateEl.textContent = label + (a ? " · " + Object.keys(a.results).length + "/" +
      a.total + " · " + duration(totals(a).elapsed_ms) : "");
    const restartBtn = this.byId("restart-run");
    if (restartBtn) restartBtn.hidden = !a;
    if (a || this.finished) {
      const t = a ? totals(a) : d.history.at(-1);
      const solvedEl = this.byId("s-solved");
      const missedEl = this.byId("s-missed");
      if (solvedEl) solvedEl.textContent = t.solved;
      if (missedEl) missedEl.textContent = (t.completed ?? t.total) - t.solved;
    }
  }

  adopt(changes) {
    for (const change of changes) {
      change.revision++;
      if (change.key === this.row.key) {
        if (change.data.count > this.row.data.count) this.finished = change.data.history.at(-1);
        this.row = change;
      } else this.parent = change;
    }
    this.render();
  }

  async save(changes) {
    await this.api("/api/collections", {method:"POST", headers:{"Content-Type":"application/json"},
      body:JSON.stringify(changes), keepalive:true});
    this.adopt(changes);
  }

  // Serialize timers and outcomes so a late timer cannot overwrite a score.
  enqueue(work) {
    const task = this.queue.then(work);
    this.queue = task.catch(error => {
      const stateEl = this.byId("run-state");
      if (stateEl) stateEl.textContent = "Save failed · " + error.message;
      if (typeof window !== "undefined" && typeof window.toast === "function") {
        window.toast(error.message, true);
      }
    });
    return task;
  }

  checkpoint(elapsed) {
    const visit = this.visit;
    if (!visit?.id) return Promise.resolve();
    const id = visit.id;
    return this.enqueue(async () => {
      if (elapsed <= visit.saved) return;
      await this.save(project(
        { row: this.row, parent: this.parent, ids: this.ids, set: this.set, setCount: this.setCount, free: visit.replay },
        id, elapsed, elapsed - visit.saved, null,
      ));
      visit.saved = elapsed;
    });
  }

  send(path, body, outcome) {
    const visit = this.visit;
    const id = body.puzzle_id;
    const time = body.elapsed_ms;
    return this.enqueue(async () => {
      const delta = Math.max(0, time - visit.saved);
      const shouldScore = !visit.recorded && !visit.replay && outcome;
      const changes = project(
        { row: this.row, parent: this.parent, ids: this.ids, set: this.set, setCount: this.setCount, free: visit.replay },
        id, time, delta, shouldScore ? outcome : null,
      );
      const response = await this.api(path, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ ...body, changes, practice_only: Boolean(this.trial || visit.recorded) }),
      });
      if (response.recorded) {
        this.adopt(changes);
        visit.saved = time;
        visit.recorded = true;
      }
      return response;
    });
  }
}
