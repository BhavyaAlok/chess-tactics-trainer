import {apiJson} from "./backend.js";
import {collectionKey, fresh, start, project, totals, describe, duration} from "./runs.js";

const $ = id => document.getElementById(id);

function choose(row, parent, set) {
  const dialog = $("run-choice");
  const d = row.data;
  $("choice-title").textContent = d.title;
  $("choice-last").textContent = "Last run · " + describe(d.history.at(-1));
  $("choice-best").textContent = "Fastest " + duration(d.fastest_ms) +
    " · Best accuracy " + Math.round(d.best_accuracy * 100) + "%";
  $("choice-parent").textContent = !parent ? "" : parent.data.active?.results[set]
    ? "This set already counts toward " + parent.data.title +
      ". Repeating it keeps the original score and time until the whole pack is complete."
    : "The first completion of this set counts toward the next unfinished pack run.";
  $("start-run").textContent = "Start run " + (d.count+1);
  dialog.showModal();
  return new Promise(resolve => dialog.addEventListener("close",
    () => resolve(dialog.returnValue === "start"), {once:true}));
}

export class Training {
  async open(cfg, deck, title, meta, beforeRestart) {
    const rows = await apiJson("/api/collections");
    const find = (key, label) => rows.find(r => r.key === key) || fresh(key, label);
    this.ids = deck.map(p => p.id);
    this.row = find(collectionKey(cfg), title);
    this.set = cfg.set;
    this.trial = cfg.trial;
    this.setCount = Number(meta.sets || 123);
    if (!cfg.mode && ["p3_2","p3_3"].includes(cfg.pack))
      this.parent = find(cfg.pack, cfg.pack === "p3_2" ? "Mixed Ladder" : "Final Practice Test");
    this.free = Boolean(cfg.mode);
    if (!this.free && !this.row.data.active && this.row.data.count)
      this.free = !await choose(this.row, this.parent, cfg.set);
    const previous = JSON.stringify(this.row.data.active);
    if (!this.free) start(this.row, this.ids);
    this.queue = Promise.resolve();
    if (!this.row.revision || previous !== JSON.stringify(this.row.data.active)) await this.save([this.row]);
    $("restart-run").hidden = this.free;
    $("restart-run").onclick = async () => {
      if (!confirm("Discard this incomplete run? Your previous runs and lifetime results will stay.")) return;
      await beforeRestart();
      await this.queue;
      const row = structuredClone(this.row);
      delete row.data.active;
      start(row, this.ids);
      await this.save([row]);
      location.reload();
    };
    return this.row.data.active?.resume_at;
  }

  begin(id) {
    this.id = id;
    const active = this.row.data.active;
    this.replay = this.free || !active || Boolean(active.results[id]);
    this.saved = active?.pending[id] || 0;
    this.recorded = false;
    this.render();
    if (!this.replay && active.resume_at !== id) {
      this.enqueue(() => this.save(project(this,id,this.saved,0,null))).catch(() => {});
    }
    return this.saved;
  }

  render() {
    const d = this.row.data;
    const a = d.active;
    const label = this.replay ? "Free practice" : a ? "Run " + (d.count+1) : "Run complete";
    $("run-state").textContent = label + (a ? " · " + Object.keys(a.results).length + "/" +
      a.total + " · " + duration(totals(a).elapsed_ms) : "");
    $("restart-run").hidden = !a;
    if (a || this.finished) {
      const t = a ? totals(a) : d.history.at(-1);
      $("s-solved").textContent = t.solved;
      $("s-missed").textContent = (t.completed ?? t.total) - t.solved;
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
    await apiJson("/api/collections", {method:"POST", headers:{"Content-Type":"application/json"},
      body:JSON.stringify(changes), keepalive:true});
    this.adopt(changes);
  }

  // Serialize timers and outcomes so a late timer cannot overwrite a score.
  enqueue(work) {
    const task = this.queue.then(work);
    this.queue = task.catch(error => {
      $("run-state").textContent = "Save failed · " + error.message;
      window.toast(error.message, true);
    });
    return task;
  }

  checkpoint(elapsed) {
    if (!this.id) return Promise.resolve();
    const id = this.id;
    return this.enqueue(async () => {
      if (elapsed <= this.saved) return;
      await this.save(project(this,id,elapsed,elapsed-this.saved,null));
      this.saved = elapsed;
    });
  }

  send(path, body, outcome) {
    return this.enqueue(async () => {
      const time = body.elapsed_ms;
      const changes = project(this,body.puzzle_id,time,Math.max(0,time-this.saved),
        this.recorded ? null : outcome);
      const response = await apiJson(path,{method:"POST",headers:{"Content-Type":"application/json"},
        body:JSON.stringify({...body,changes,practice_only:Boolean(this.trial || this.recorded)})});
      if (response.recorded) {
        this.adopt(changes);
        this.saved = time;
        this.recorded = true;
      }
      return response;
    });
  }
}
