import {apiJson, appUrl, isStaticMode, loadStaticMeta} from "./backend.js";
import {totals, duration, describe, fresh, packProgress, startPack, perCorrect, bests} from "./runs.js";

const $ = id => document.getElementById(id);
const page = document.body.dataset.page;
const params = new URLSearchParams(location.search);
const packs = {p1_tagged:"1.2 Tagged", p1_mixed:"1.3 Untagged", p2_1:"2.1 Thematic",
  p3_1:"3.1 Daily Mixed", p3_2:"3.2 Mixed Ladder", p3_3:"3.3 Final Test", pre:"Pre-alignment"};
const label = key => packs[key] || (key || "Mixed").replaceAll("_"," ");
const pct = n => n == null ? "—" : Math.round(n*100) + "%";
const ratio = (rows,field) => rows.length ? rows.filter(r => r[field]==="solved").length/rows.length : null;

function node(tag, text, cls="") {
  const el = document.createElement(tag);
  el.textContent = text;
  el.className = cls;
  return el;
}

function link(title, path) {
  const a = node("a",title,"btn sm");
  a.href = appUrl(path);
  return a;
}

function table(id, headers, rows) {
  const t = node("table","","table");
  const head = t.createTHead().insertRow();
  headers.forEach(h => head.append(node("th",h)));
  const body = t.createTBody();
  for (const values of rows) {
    const tr = body.insertRow();
    for (const v of values) tr.insertCell().append(v);
  }
  $(id).replaceChildren(rows.length ? t : node("p","No results yet.","muted"));
}

function playPath(key) {
  const [pack, part] = key.split(":");
  return "/play?" + new URLSearchParams({pack, ...(part ? {[pack==="p2_1"?"track":"set"]:part} : {})});
}

function runText(d) {
  if (!d.active) return d.count ? "Run " + d.count + " · " + describe(d.history.at(-1)) : "";
  const t = totals(d.active);
  return "Run " + (d.count+1) + " · " + t.completed + "/" + d.active.total +
    " visited · " + pct(t.completed ? t.solved/t.completed : null) + " solved · " +
    perCorrect(t) + " per correct · " + duration(t.elapsed_ms) + " elapsed";
}

function home(rows, runs) {
  for (const {key,data} of runs.filter(r => r.data.active && !["p3_2","p3_3"].includes(r.key))) {
    const row = node("div","","run-line");
    row.append(node("strong",data.title),node("span",runText(data),"small"),link("Resume",playPath(key)));
    $("continue").append(row);
    $("continue").hidden = false;
  }
  if (location.hash === "#trial") $("trial").open = true;
  const trials = rows.filter(r => r.key.startsWith("trial:"));
  for (const r of trials) {
    const el = document.querySelector('[data-trial="' + Number(r.key.split(":")[1]) + '"]');
    if (el && runText(r.data)) el.append(" · " + runText(r.data));
  }
  $("reset-trial").onclick = async () => {
    if (!confirm("Clear only the four trial sets?")) return;
    const changes = trials.map(r => ({...r,data:fresh(r.key,r.data.title).data}));
    await apiJson("/api/collections",{method:"POST",headers:{"Content-Type":"application/json"},
      body:JSON.stringify(changes)});
    location.hash = "trial";
    location.reload();
  };
}

function cards(runs) {
  const byKey = new Map(runs.map(r => [r.key,r.data]));
  for (const a of document.querySelectorAll('main a[href*="play?"]')) {
    const q = new URL(a.href).searchParams;
    const key = [q.get("pack"), q.get("track") || q.get("set")].filter(Boolean).join(":");
    const d = byKey.get(key);
    if (!d || !runText(d) || a.id === "p3-merged-cta" || a.id === "pre-merged-cta") continue;
    const caption = node("span",runText(d),"run-caption");
    if (d.active && d.count) caption.append(" · Last " + describe(d.history.at(-1)));
    if (a.classList.contains("btn")) a.after(caption);
    else a.append(caption);
  }
  const pre = [...document.querySelectorAll("[data-pre-set]")];
  if (pre.length) {
    const next = pre.find(a => !byKey.get("pre:"+a.dataset.preSet)?.count);
    if (next) {
      $("pre-merged-cta").href = next.href;
      $("pre-merged-cta").textContent = "Open set " + next.dataset.preSet;
    }
  }
  const items = [...document.querySelectorAll("[data-p3-set]")];
  if (!items.length) return;
  const pack = items[0].dataset.p3Pack;
  const parent = byKey.get(pack);
  const cycle = pack === "p3_2" || pack === "p3_3";
  const seen = parent?.active?.results || {};
  const next = items.find(a => cycle ? !seen[a.dataset.p3Set] : !byKey.get(pack+":"+a.dataset.p3Set)?.count);
  if (next) {
    $("p3-merged-cta").href = next.href;
    $("p3-merged-cta").textContent = "Open " + next.querySelector(".name").textContent;
  }
  if (cycle) {
    const t = packProgress(pack, runs);
    const total = items.reduce((n,a) => n + Number(a.dataset.count),0);
    const done = t ? t.completed : total;
    $("p3-merged-count").textContent = done + " / " + total + " attempted";
    $("p3-merged-pct").textContent = pct(done/total);
    $("p3-merged-bar").style.width = 100*done/total + "%";
    if (t) {
      $("pack-run").textContent = packText(t,items.length);
    } else {
      $("pack-run").textContent = "Overall run " + parent.count + " finished · " +
        describe(parent.history.at(-1)) + ". Individual sets are independent until you start another overall run.";
      $("p3-merged-cta").hidden = true;
      const button = $("start-pack");
      button.hidden = false;
      button.textContent = "Start overall run " + (parent.count+1);
      button.onclick = async () => {
        button.disabled = true;
        try {
          const row = structuredClone(runs.find(r => r.key === pack));
          startPack(row, items.length);
          await apiJson("/api/collections", {method:"POST", headers:{"Content-Type":"application/json"},
            body:JSON.stringify([row])});
          location.reload();
        } catch (error) {
          window.toast(error.message,true);
          button.disabled = false;
        }
      };
    }
  }
}

function packText(t, count) {
  return "Overall run " + t.number + " · " + t.sets + "/" + count + " sets finished · " +
    t.partial + " in progress · " + t.completed + " puzzles attempted · " +
    pct(t.completed ? t.solved/t.completed : null) + " solved · " + perCorrect(t) +
    " per correct · " + duration(t.elapsed_ms) + " elapsed";
}

function notebook(states) {
  const list = states.filter(s => s.times_failed);
  for (const field of ["pack","track"]) {
    const select = $("nb-"+field);
    for (const key of [...new Set(list.map(s => s[field]).filter(Boolean))].sort())
      select.add(new Option(label(key),key));
    if (params.get(field)) select.value = params.get(field);
    if (!select.value) select.selectedIndex = 0;
    select.onchange = render;
  }
  $("nb-sort").onchange = render;
  function render() {
    const pack = $("nb-pack").value, track = $("nb-track").value;
    const filtered = list.filter(s => (!pack || s.pack === pack) && (!track || s.track === track));
    const open = filtered.filter(s => s.recovery_count < 2);
    open.sort((a,b) => ($("nb-sort").value === "most" && b.times_failed-a.times_failed) ||
      b.last_played_at.localeCompare(a.last_played_at));
    $("rev-stat-mistakes").textContent = open.length;
    $("nb-resolved").textContent = filtered.length - open.length;
    const path = "/play?" + new URLSearchParams({mode:"mistakes",pack,track});
    $("nb-play").hidden = !open.length;
    $("nb-play").href = appUrl(path);
    table("nb-list",["Puzzle","Pack","Track","Times failed","Recovery","Last played",""],
      open.map(s => [s.puzzle_id,label(s.pack),label(s.track),s.times_failed,
        s.recovery_count+"/2",s.last_played_at.slice(0,10),link("Practise",path+"&start="+encodeURIComponent(s.puzzle_id))]));
  }
  render();
}

function stats(t, states, runs) {
  const extra = Number(t.meta.find(r => r.key==="extra_ms")?.value || 0);
  const time = t.collections.reduce((sum,r) => sum+(r.data.lifetime_ms||0),extra);
  const history = t.rating_history;
  const rating = t.meta.find(r => r.key==="user_rating")?.value || 1500;
  const known = states.filter(s => s.first_result);
  for (const [name,value] of [["Rating",rating],["Attempted",states.length],["First try",pct(ratio(known,"first_result"))],
    ["Unresolved",states.filter(s=>s.times_failed && s.recovery_count<2).length],
    ["Minutes",Math.round(time/60000)],["Resolved",states.filter(s=>s.recovery_count===2).length]]) {
    const stat = node("div","","stat");
    stat.append(node("div",value,"n"),node("div",name,"l"));
    $("overview").append(stat);
  }
  const values = [1500,...history.map(r => r.rating)];
  const lo = Math.min(...values), hi = Math.max(...values);
  const svg = document.createElementNS("http://www.w3.org/2000/svg","svg");
  svg.setAttribute("viewBox","0 0 800 110");
  svg.setAttribute("preserveAspectRatio","none");
  const line = document.createElementNS(svg.namespaceURI,"polyline");
  line.setAttribute("points",values.map((v,i) => [800*i/(history.length||1),105-100*(v-lo)/(hi-lo||1)].join(",")).join(" "));
  line.setAttribute("stroke","currentColor");
  line.setAttribute("stroke-width",2);
  line.setAttribute("fill","none");
  svg.append(line);
  $("elo-chart").append(node("p",history.length+" rated puzzles · Low "+lo+" · High "+hi,"small muted"));
  if (history.length) $("elo-chart").append(svg);

  const select = $("history-select");
  for (const pack of ["p3_2","p3_3"]) {
    if (!runs.some(r => r.key === pack) && runs.some(r => r.key.startsWith(pack+":")))
      runs.push(fresh(pack,packs[pack]));
  }
  for (const r of runs) select.add(new Option(r.data.title,r.key));
  select.hidden = !runs.length;
  select.onchange = () => {
    const d = runs.find(r=>r.key===select.value)?.data;
    table("history",["Run","Finished","Solved","Solve %","Time per correct response"],
      (d?.history || []).map(h => [h.number,h.completed_at.slice(0,10),h.solved+"/"+h.total,
        pct(h.solved/h.total),perCorrect(h)]));
    if (d?.count) $("history").prepend(node("p",d.count+" runs · "+bests(d)));
    if (["p3_2","p3_3"].includes(select.value)) {
      const t = packProgress(select.value,runs);
      if (t) $("history").prepend(node("p",packText(t,d.active?.total || 123)));
    } else if (d?.active) $("history").prepend(node("p",runText(d)));
  };
  select.onchange();
  const groups = new Map();
  for (const s of known) {
    if (!groups.has(s.track)) groups.set(s.track,[]);
    groups.get(s.track).push(s);
  }
  table("motifs",["Motif","Puzzles","First","Latest","Change"],[...groups].map(([key,rows]) => {
    const a = ratio(rows,"first_result"), b = ratio(rows,"status");
    return [label(key),rows.length,pct(a),pct(b),Math.round((b-a)*100)+" pp"];
  }));
}

async function boot() {
  if ($("trainer") || (page === "stats" && !$("overview"))) return;
  const detailed = ["stats","review"].includes(page);
  const t = detailed ? (await apiJson("/api/export")).tables : {collections:await apiJson("/api/collections")};
  const ids = detailed ? new Set(isStaticMode() ? (await loadStaticMeta()).active_ids : await apiJson("/api/active-ids")) : null;
  const states = t.puzzle_state?.filter(s => ids.has(s.puzzle_id));
  const runs = t.collections.filter(r=>!r.key.startsWith("trial:") && r.key!=="notebook"
      && (!r.key.startsWith("pre:") || document.querySelector(".sidebar-foot .sidebar-note[href]")))
    .sort((a,b)=>String(b.data.updated_at).localeCompare(String(a.data.updated_at)));
  if (page==="home") home(t.collections,runs);
  else if (page==="review") notebook(states);
  else if (page==="stats") stats(t,states,runs);
  else cards(runs);
}
window.addEventListener("pageshow", e => { if (e.persisted) location.reload(); });
boot().catch(error => window.toast(error.message,true));
