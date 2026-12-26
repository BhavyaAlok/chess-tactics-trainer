import {apiJson, appUrl, setLabel} from "./backend.js";
import {PACK_CODES} from "./packs.js";
import {fresh, packProgress, startPack, perCorrect, bests, runSummary, combine,
  accuracy, outcomes, groupSetsByRange} from "./runs.js";

const $ = id => document.getElementById(id);
const page = document.body.dataset.page;
const root = $("training-view");
const params = new URLSearchParams(location.search);
const codes = PACK_CODES;
const names = {p1_tagged:"Tagged practice", p1_mixed:"Untagged practice", p2_1:"Thematic practice",
  p3_1:"Daily Mixed Sets", p3_2:"Mixed Ladder", p3_3:"Final Practice Test", pre:"Pre-alignment",
  pv_0:"Visualize trial", pv_1:"Visualize elementary"};
const mixed = ["p3_1","p3_2","p3_3"];
const phases = [["p1_tagged","p1_mixed"], ["p2_1"], mixed];
const phaseNames = ["Learning","Practice","Apply the Concepts"];
const pct = n => n == null ? "—" : Math.round(n*100)+"%";
const rate = r => pct(accuracy(r));
const speed = r => r ? perCorrect(r) : "—";
const signed = n => (n>0?"+":"")+n;
const sum = values => values.reduce((a,b)=>a+b,0);
const open = s => s.times_failed && s.recovery_count < 2;
const url = (path,query) => appUrl(path+"?"+new URLSearchParams(query));
const escape = text => String(text).replaceAll("&","&amp;").replaceAll("<","&lt;").replaceAll(">","&gt;").replaceAll('"',"&quot;");
const panel = content => `<section class="panel-box">${content}</section>`;
const grid = items => `<div class="tr-grid">${items.join("")}</div>`;
const flex = (...items) => `<div class="tr-flex">${items.join("")}</div>`;
const small = text => `<small>${text}</small>`;
const badge = pack => {
  const code = codes[pack] || pack;
  const tone = /^[1-3]/.test(code) ? code[0] : code.startsWith("V") ? "2" : "1";
  return `<span class="tr-code tone-${tone}">${escape(code)}</span>`;
};
const bar = fraction => `<div class="tr-bar"><span style="width:${100*(fraction||0)}%"></span></div>`;
const meter = (n,total) => `<div class="tr-meter">${bar(n/total)}<span>${n}/${total}</span></div>`;
const action = (path,title,primary=false) => `<a class="btn sm${primary?' primary':''}" href="${path}">${title}</a>`;
const head = (cls, labels) => `<div class="tr-row tr-head ${cls}">${labels.map(x=>`<span>${x}</span>`).join("")}</div>`;
const stat = (label,value) => `<span class="tr-value" data-label="${label}">${value}</span>`;
const strip = (runs,r,caption="Runs") => `<div class="tr-strip">${
  [[caption,runs],["Avg / correct",speed(r)],["Accuracy",rate(r)]].map(([k,v])=>`<div>${small(k)}<b>${v}</b></div>`).join("")}</div>`;
const buttons = (id,labels,active) => `<div class="tr-tabs">${labels.map((label,i)=>
  `<button type="button" class="btn sm${active===i?' primary':''}" data-${id}="${i}" aria-pressed="${active===i}">${label}</button>`).join("")}</div>`;

let tables, catalog, states, runs, rating, lessons;
const byKey = new Map();
const run = key => byKey.get(key)?.data;
const trackName = key => escape(catalog.tracks.find(t=>t.key===key)?.label || "Other tactics");
const filtered = (pack,track) => states.filter(s=>(!pack || s.pack===pack) && (!track || s.motif===track));
const scope = (pack,track) => ({...(pack && {pack}), ...(track && {track})});
function fix(pack,track) {
  const count = filtered(pack,track).filter(open).length;
  return count ? `<a class="tr-fix" href="${url('/review',scope(pack,track))}">${count} to fix →</a>` : "";
}

function collectionName(key) {
  const [pack,part] = key.split(":");
  if (pack==="p2_1" || pack==="pv_0") return part==="all" ? (pack==="pv_0" ? "All visualization trial" : "All thematic practice") : (pack==="pv_0" ? "V.0 · " : "") + trackName(part);
  return names[pack]+(part ? " / "+setLabel(pack,part) : "");
}

function playPath(key) {
  const [pack,part] = key.split(":");
  if (pack==="pv_0" || pack==="pv_1") return url("/visualize/play",{pack,...(part && {[pack==="pv_0"?"track":"set"]:part})});
  return url("/play",{pack,...(part && {[pack==="p2_1"?"track":"set"]:part})});
}

function journey(detail=false) {
  const statuses = [
    `${lessons.complete} of ${lessons.chapters} chapters`,
    `${new Set(filtered("p2_1").map(s=>s.motif)).size} of ${catalog.tracks.length} tracks tried`,
    `${runs.filter(r=>mixed.includes(r.key.split(":")[0]) && r.key.includes(":") && r.data.count).length} sets complete`
  ];
  return phases.map((packs,i)=>{
    const rows = states.filter(s=>packs.includes(s.pack));
    const covered = rows.length + (i===0 ? lessons.done : 0);
    const total = sum(packs.map(p=>catalog.totals[p])) + (i===0 ? lessons.total : 0);
    const r = outcomes(rows);
    const href = detail ? "#phase-"+i : appUrl("/phase"+(i+1));
    return `<a href="${href}" class="tr-path panel-box tone-${i+1}" data-home-card="phase${i+1}">
      <span class="tr-piece" aria-hidden="true">${["♟","♞","♜"][i]}</span>
      <span class="tr-kicker">Phase 0${i+1}</span><h3>${phaseNames[i]}</h3>
      ${flex(`<strong>${pct(covered/total)}</strong>`,`<small data-card-coverage>${covered.toLocaleString("en-US")} / ${total.toLocaleString("en-US")} covered</small>`)}
      ${bar(covered/total)}
      ${flex(small(detail ? rate(r)+" clean · "+speed(r)+" avg" : statuses[i]),"↗")}
    </a>`;
  }).join("");
}

function home() {
  $("journey").innerHTML = journey();
  $("home-rating-value").textContent = rating.toLocaleString("en-US")+" Elo ↗";
  $("home-stat-mistakes").textContent = states.filter(open).length+" to fix →";
  const seen = new Set();
  const rows = [];
  for (const {key,data} of runs) {
    const [pack,part] = key.split(":");
    if (!data.active || seen.has(pack) || pack==="pre" || (mixed.includes(pack) && !part)) continue;
    const r = runSummary(data);
    const first = !rows.length;
    rows.push(`<div class="tr-row tr-resume${first?' tr-recent':''}">
      <div class="tr-name">${badge(pack)}<b>${collectionName(key)}${first?small("Last played"):""}</b></div>
      ${meter(r.total,Number(data.active.total))}${stat("Runs",Number(data.count))}
      ${stat("Avg",speed(r))}${stat("Acc",rate(r))}${action(playPath(key),"Resume →",first)}</div>`);
    seen.add(pack);
  }
  $("continue").hidden = !rows.length;
  $("continue").querySelector(".tr-list").innerHTML =
    head("tr-resume",["Training","Progress","Runs","Avg / correct","Accuracy",""])+rows.join("");
  const trials = tables.collections.filter(r=>r.key.startsWith("trial:"));
  $("trial-count").textContent = trials.filter(r=>r.data.count).length+" of 4 trial sets complete";
  for (const a of root.querySelectorAll("[data-trial]")) {
    const r = runSummary(trials.find(t=>t.key==="trial:"+a.dataset.trial)?.data);
    a.insertAdjacentHTML("beforeend",small((r?.total||0)+"/9 · "+rate(r)));
  }
  if (location.hash==="#trial") {
    $("trial").open = true;
    $("trial").scrollIntoView();
  }
  $("reset-trial").onclick = async () => {
    if (!confirm("Clear only the four trial sets?")) return;
    await save(trials.map(r=>({...r,data:fresh(r.key,r.data.title).data})), "trial");
  };
}

async function save(changes,hash) {
  try {
    await apiJson("/api/collections",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(changes)});
    if (hash) location.hash = hash;
    location.reload();
  } catch(error) {
    window.toast(error.message,true);
    if ($("start-pack")) $("start-pack").disabled = false;
  }
}

function trainingItem(pack,track) {
  const key = track ? pack+":"+track : pack;
  const d = run(key);
  const rows = filtered(pack,track==="all"?null:track);
  const r = runSummary(d) || (track ? null : outcomes(rows));
  const total = catalog.tracks.find(t=>t.key===track)?.present ?? catalog.totals[pack];
  // Tracks have independent runs even when the same IDs were seen in All Thematic.
  const done = track ? (r?.total || 0) : d?.active ? r.total : rows.length;
  return {key,d,r,total,done,count:Number(d?.count||0),cta:d?.active?"Resume":d?.count?"Rerun":"Start"};
}

function drillHistory(d) {
  if (!d?.count) return small("No completed runs yet.");
  return d.history.map(h=>flex("Run "+Number(h.number),rate(h),speed(h))).join("");
}

function learning(detail=false) {
  const intro = `<div class="tr-path panel-box tone-1" style="cursor:default"><div data-p1-stage="learn">
    <span class="tr-kicker">Stage 1.1</span><h3>Motif chapters</h3>
    ${flex(`<strong>${pct(lessons.done/lessons.total)}</strong>`,small(`${lessons.done} / ${lessons.total} examples`))}
    ${bar(lessons.done/lessons.total)}
    ${small(`${lessons.complete} / ${lessons.chapters} chapters`)}</div>
    ${action(appUrl("/phase1/chapters"),"Browse chapters →")}</div>`;
  return grid([intro,...phases[0].map((pack,idx)=>{
    const {key,d,r,total,done,count,cta} = trainingItem(pack);
    const text = d?.active ? "Resume "+done+"/"+total : count ? "Rerun" : "Start run";
    return `<div class="tr-path panel-box tone-${idx+2}" style="cursor:default"><div data-p1-stage="${pack}">
      ${flex(`<span class="tr-kicker">Stage ${codes[pack]}</span>`,fix(pack))}
      <h3>${names[pack]}</h3>
      ${flex(`<strong>${pct(done/total)}</strong>`,small(`${done} / ${total} ${d?.active?"in run":"covered"}`))}
      ${bar(done/total)}${strip(count,r)}</div>
      ${detail ? drillHistory(d)+(count?history(key):"") : action(playPath(key),text+" →",cta==="Resume")}</div>`;
  })]);
}

function practice(detail=false) {
  const all = trainingItem("p2_1","all");
  const summary = panel(flex("<h3>All thematic practice</h3>",fix("p2_1"),
    detail ? history(all.key) : action(playPath(all.key),all.cta+" all tracks →",true))+
    flex(meter(all.done,all.total),strip(all.count,all.r)));
  const rows = catalog.tracks.map(({key:track,label},i)=>{
    const {key,d,r,total,done,count,cta} = trainingItem("p2_1",track);
    const href = playPath(key);
    const comparison = d?.history.length>1 ? dots(accuracy(d.history[0]),accuracy(d.history.at(-1))) : "—";
    return `<div class="tr-row tr-track" data-p2-track="${track}">
      <a class="tr-name tr-stretch" href="${href}"><small>${i+1}</small><b>${escape(label)}</b></a>
      ${meter(done,total)}${stat("Runs",count)}${stat("Avg",speed(r))}
      ${detail?`<div class="tr-comparison">${comparison}</div>`:stat("Acc",rate(r))}
      <div class="tr-miss">${fix("p2_1",track)}</div>
      ${detail ? history(key) : action(href,cta,!!d?.active)}</div>`;
  });
  return summary+"<h2>Practice by track</h2>"+small("Each track has its own runs. All thematic practice is scored separately.")+`<div class="tr-list panel-box${detail?' analytical':''}">
    ${head("tr-track",["Track","Progress","Runs","Avg",detail?"First → latest":"Accuracy","Fix",detail?"History":""])}${rows.join("")}</div>`;
}

function packInfo(pack) {
  const parent = run(pack);
  const cycle = pack!=="p3_1";
  const progress = cycle ? packProgress(pack,runs) : null;
  const archived = cycle && !progress;
  const sets = catalog.sets[pack].map((count,i)=>{
    const number = i+1, key = pack+":"+number;
    const d = run(key);
    const frozen = parent?.active?.results[number];
    const done = cycle ? archived || !!frozen : !!d?.count;
    const eligible = !cycle || (d?.active?.pack_run ?? 1)===progress?.number;
    const current = runSummary(d);
    // Archived parents retain totals only. Use labeled latest set results for browsing.
    const result = frozen || (cycle && !archived ? (eligible && d?.active ? current : null) : current);
    return {key,number,count,d,done,current,result,eligible,label:setLabel(pack,number)};
  });
  const completed = sets.filter(s=>s.done).length;
  const summary = cycle ? (archived ? runSummary(parent) : {...progress,total:progress.completed})
    : combine(sets.map(s=>s.result));
  return {pack,sets,completed,summary,cycle,archived,progress,parent};
}

function rangeView(info,detail) {
  const {sets,archived} = info;
  return groupSetsByRange(sets).map(group=>{
    const completed = group.filter(s=>s.done).length;
    const scores = group.map(s=>accuracy(s.result)).filter(n=>n!=null);
    const range = scores.length ? pct(Math.min(...scores))+" – "+pct(Math.max(...scores)) : "—";
    const avg = rate(combine(group.map(s=>s.result)));
    const cards = group.map(({number,key,d,current,result,done,label,count})=>{
      const status = d?.active ? "Active "+current.total+"/"+count : done ? "Complete" : d?.count ? "Independent" : "Not started";
      const frozenScore = !archived && result && result!==current && (d?.active || result.number!==current?.number)
        ? small("Cycle score "+rate(result)) : "";
      if (detail) return `<div class="tr-row tr-set-detail"><b>${label}${frozenScore}</b>${stat("Runs",Number(d?.count||0))}
        ${stat("Acc",rate(current))}${stat("Avg",speed(current))}<span>${status}</span>${history(key)}</div>`;
      return `<a class="tr-set" data-p3-set="${number}" data-count="${count}" href="${playPath(key)}">
        ${flex(`<b>${label}</b>`,rate(current))}${small(status)}
        ${small(Number(d?.count||0)+" runs · "+speed(current)+" avg")}
        ${frozenScore}</a>`;
    });
    return `<details class="tr-band panel-box"><summary class="tr-row tr-range">
      <b>Sets ${group[0].number}–${group.at(-1).number}</b>${meter(completed,group.length)}
      <span>${avg} avg</span>${detail?small(range):""}
      <span class="tr-open">${detail?"Inspect":"View"} ▾</span><span class="tr-close">Hide ▴</span>
      </summary><div class="${detail?'tr-list':'tr-sets'}">${detail?head("tr-set-detail",["Set","Runs","Accuracy","Avg time","Latest status","History"]):""}${cards.join("")}</div></details>`;
  }).join("");
}

function applyHub() {
  return grid(mixed.map((p,i)=>{
    const item = packInfo(p);
    const prefix = item.cycle ? "Cycle "+(item.progress?.number||Number(item.parent.count))+" · " : "";
    const ratio = item.sets.length ? item.completed / item.sets.length : 0;
    return `<a class="tr-path panel-box tone-${i+1}" href="${appUrl('/phase3/'+(i+1))}">
      <span class="tr-kicker">Stage ${codes[p]}</span><h3>${names[p]}</h3>
      ${flex(`<strong>${pct(ratio)}</strong>`,small(`${item.completed} / ${item.sets.length} sets`))}
      ${bar(ratio)}
      ${flex(small(prefix+rate(item.summary)+" accuracy"),"↗")}</a>`;
  }));
}

function applyPage(pack,detail=false) {
  const info = packInfo(pack);
  const {completed,sets,summary,cycle,archived,progress,parent} = info;
  const number = Number(parent?.count||0)+(archived?0:1);
  // Runs are ordered by last activity, just as on Home.
  const resumable = new Set(sets.filter(s=>!s.done && s.eligible && s.d?.active).map(s=>s.key));
  const recent = runs.find(r=>resumable.has(r.key));
  const next = sets.find(s=>s.key===recent?.key) ||
    sets.find(s=>!s.done && !s.d?.active) || sets.find(s=>!s.done) || sets.find(s=>s.d?.active) || sets[0];
  const cta = (next.d?.active?"Resume ":next.d?.count?"Rerun ":"Start ")+(cycle?"":"Daily ")+next.label+" →";
  const start = archived ? `<button class="btn primary" id="start-pack">Start overall cycle ${number+1}</button>`
    : action(playPath(next.key),cta,true);
  const note = archived ? "Cycle complete. Set results below show the latest runs, including independent replays."
    : cycle ? "Only the first completion of each set counts. Independent runs must restart to count in this cycle."
    : "Each daily set has its own run. Averages use the current or latest run per set.";
  const counts = `<div id="pack-run"><b>${cycle?"Cycle "+number+" · ":""}${completed}/${sets.length} sets finished</b>
    ${progress?.partial?small(progress.partial+" in progress"):""}${bar(completed/sets.length)}
    <small id="p3-merged-count">${summary.total} / ${catalog.totals[pack]} attempted</small></div>`;
  return panel(flex("<h2>"+names[pack]+"</h2>",fix(pack),
    detail ? (cycle?history(pack):"") : start) +
    flex(counts,strip(cycle?number:sum(sets.map(s=>Number(s.d?.count||0))),summary,cycle?"Cycle":"Runs"))+small(note))+
    "<h2>"+(detail?"Inspect sets":"Browse sets")+"</h2>"+rangeView(info,detail);
}

function notebook(by=0) {
  const pack = params.get("pack"), track = params.get("track");
  const isV = p => p === "pv_0" || p === "pv_1";
  const rows = filtered(pack,track).filter(r=>r.times_failed);
  const mistakes = rows.filter(open);
  const drillable = mistakes.filter(r=>!isV(r.pack));
  const counts = new Map();
  for (const s of mistakes) {
    const key = by?s.motif:s.pack;
    counts.set(key,(counts.get(key)||0)+1);
  }
  const max = Math.max(1,...counts.values());
  const title = (p,t) => [p && codes[p],t ? trackName(t) : names[p]].filter(Boolean).join(" ");
  const path = (p,t,random=false)=>url("/play",{mode:"mistakes",...scope(p,t),...(random && {random:1})});
  const groups = [...counts].sort(([a,x],[b,y])=>by ? y-x : (codes[a] || a).localeCompare(codes[b] || b));
  const list = groups.map(([key,n])=>{
    if (!by && isV(key)) {
      return `<div class="tr-row tr-group" aria-disabled="true" style="opacity:.8; cursor:default">
        <b>${title(key,null)}</b>${bar(n/max)}<span>${n} open</span><span class="badge">TBD</span></div>`;
    }
    return `<a class="tr-row tr-group" href="${path(by?pack:key,by?key:track)}">
      <b>${by?trackName(key):title(key,null)}</b>${bar(n/max)}<span>${n} open</span><b>Fix →</b></a>`;
  });
  const vOnly = isV(pack) || (mistakes.length > 0 && drillable.length === 0);
  const cta = drillable.length && !isV(pack)
    ? `<a id="nb-play" class="btn primary" href="${path(pack,track,true)}">Practice random mistake →</a>`
    : vOnly ? `<span class="badge">Visualize replay: TBD</span>` : "";
  const note = isV(pack)
    ? "Visualize failure history is kept here. Replaying Visualize mistakes inside the Notebook is TBD."
    : "Two consecutive clean solves clear a mistake. Another failure resets recovery." +
      (mistakes.length > drillable.length ? " Visualize failures are kept in history (Notebook replay TBD)." : "");
  $("tr-content").innerHTML = (pack || track ? flex("<b>Filtered to "+title(pack,track)+"</b>",action(appUrl("/review"),"Clear filter")) : "")+
    panel(flex(`<div><h3><span id="rev-stat-mistakes">${mistakes.length}</span> open · <span id="nb-resolved">${rows.length-mistakes.length}</span> resolved</h3>
      ${small(note)}</div>`, cta))+
    buttons("by",["By phase","By motif"],by)+`<div class="panel-box tr-list" id="nb-list">${list.join("")||"<p>No open mistakes here.</p>"}</div>`;
}

function history(key) {
  const d = run(key);
  if (!d?.count) return '<span class="tr-no-history" aria-label="No completed runs">—</span>';
  return `<button class="btn sm" data-history="${key}">History</button>`;
}

function showHistory(key) {
  const d = run(key);
  const dialog = document.createElement("dialog");
  dialog.className = "tr-history";
  dialog.innerHTML = flex("<h2>"+collectionName(key)+"</h2>",'<form method="dialog"><button class="btn sm">Close</button></form>')+
    `<p>${Number(d.count)} completed · ${bests(d)}</p>
    <table class="table"><thead><tr><th>Run</th><th>Finished</th><th>Clean</th><th>Accuracy</th><th>Avg / correct</th></tr></thead>
    <tbody>${d.history.map(h=>`<tr><td>${Number(h.number)}</td><td>${escape(h.completed_at.slice(0,10))}</td>
      <td>${Number(h.solved)}/${Number(h.total)}</td><td>${rate(h)}</td><td>${speed(h)}</td></tr>`).join("")}</tbody></table>`;
  root.append(dialog);
  dialog.onclose=()=>dialog.remove();
  dialog.showModal();
}

function dots(a,b) {
  if (a==null || b==null) return "—";
  return `<div class="tr-dots">${small(pct(a)+" → "+pct(b))}<div>
    <i style="left:${100*Math.min(a,b)}%;width:${100*Math.abs(a-b)}%"></i>
    <b style="left:${100*a}%"></b><b style="left:${100*b}%"></b></div></div>`;
}

function comparison(rows) {
  const known = rows.filter(s=>s.first_result);
  const first = accuracy(outcomes(known,true)), latest = accuracy(outcomes(known));
  return {first,latest,gain:first==null?null:Math.round((latest-first)*100)};
}

function motifs() {
  const groups = new Map();
  for (const s of states) {
    if (!groups.has(s.motif)) groups.set(s.motif,[]);
    groups.get(s.motif).push(s);
  }
  return [...groups].map(([key,rows])=>{
    const r = outcomes(rows);
    return {key,r,acc:accuracy(r),gain:comparison(rows).gain,
      avg:r.solved && r.correct_ms!=null ? r.correct_ms/r.solved : -1,
      missed:sum(rows.map(s=>Number(s.times_failed))),resolved:rows.filter(s=>s.recovery_count===2).length};
  }).sort((a,b)=>a.acc-b.acc);
}

function eloChart() {
  const values = [1500,...tables.rating_history.map(r=>Number(r.rating))];
  const lo = Math.min(...values), hi = Math.max(...values);
  if (values.length===1) return small("No rated puzzles yet.");
  const points = values.map((v,i)=>[300*i/(values.length-1),58-54*(v-lo)/(hi-lo||1)].join(","));
  return `<div class="tr-elo">${flex(small("Elo · low "+lo),small("High "+hi))}
    <svg viewBox="0 0 300 62" role="img" aria-label="Rating history, ${values.length-1} results">
    <polyline fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round" points="${points.join(" ")}"/></svg></div>`;
}

function overview() {
  const repeats = runs.filter(r=>r.data.history.length>1 && !mixed.includes(r.key)).map(({key,data})=>{
    const first = data.history[0], latest = data.history.at(-1);
    return {key,first,latest,gain:accuracy(latest)-accuracy(first)};
  }).sort((a,b)=>b.gain-a.gain);
  const gains = repeats.filter(r=>r.gain>0);
  const first = combine(repeats.map(r=>r.first)), last = combine(repeats.map(r=>r.latest));
  const delta = first.solved && last.solved && first.correct_ms!=null && last.correct_ms!=null
    ? (last.correct_ms/last.solved-first.correct_ms/first.solved)/1000 : null;
  const time = sum(tables.collections.filter(r=>!r.key.startsWith("trial:")).map(r=>Number(r.data.lifetime_ms||0)))+
    Number(tables.meta.find(r=>r.key==="extra_ms")?.value||0);
  const minutes = Math.round(time/60000);
  const total = sum(Object.values(catalog.totals))+lessons.total;
  const current = outcomes(states);
  const cards = [
    ["Puzzle Elo",rating.toLocaleString("en-US"),signed(rating-1500)+" since start"],
    ["Coverage",pct((states.length+lessons.done)/total),(states.length+lessons.done).toLocaleString("en-US")+" / "+total.toLocaleString("en-US")+" covered"],
    ["Clean rate",rate(current),rate(outcomes(states,true))+" first try"],
    ["Avg / correct",speed(current),delta==null?"Latest clean solves":"Repeat runs "+signed(Number(delta.toFixed(1)))+"s vs run 1"],
    ["Trained",Math.floor(minutes/60)+"h "+minutes%60+"m","Total active time"],
    ["Mistakes",fix()||"0 open",states.filter(s=>s.recovery_count===2).length+" resolved"]
  ];
  const insight = repeats.length ? `<h3>Repeat accuracy went from ${rate(first)} to ${rate(last)}</h3>
    ${small("First vs latest completed run across "+repeats.length+" repeated collections.")}
    ${delta==null?"":small("Average clean time "+speed(first)+" → "+speed(last)+" ("+signed(Number(delta.toFixed(1)))+"s).")}`
    : "<h3>Rating history</h3>"+small("Solve a rated puzzle to start your rating history.");
  const improvements = gains.slice(0,6).map(r=>flex(collectionName(r.key),dots(accuracy(r.first),accuracy(r.latest))));
  const weak = motifs().slice(0,6).map(({key,r})=>`<div>${flex(trackName(key),fix(null,key))}${flex(bar(accuracy(r)),rate(r))}</div>`);
  return `<div class="tr-grid" id="overview">${cards.map(([k,v,n])=>`<div class="stat">${small(k)}<strong>${v}</strong>${small(n)}</div>`).join("")}</div>`+
    panel(flex("<div>"+insight+"</div>",eloChart()))+"<h2>Coverage by phase</h2>"+`<div class="tr-grid">${journey(true)}</div>
    <div class="tr-pair">${panel("<h3>Biggest improvements</h3>"+small("First ○ → Latest ●")+ (improvements.join("")||small("No gains recorded yet.")))}
    ${panel("<h3>Weakest motifs</h3>"+(weak.join("")||small("Attempt a puzzle to see motif accuracy.")))}</div>`;
}

function motifPage(sort) {
  const rows = motifs();
  if (sort) {
    const field = ["","missed","avg","gain"][sort];
    rows.sort((a,b)=>(b[field]??-Infinity)-(a[field]??-Infinity));
  }
  return buttons("sort",["Weakest","Most missed","Slowest","Most improved"],sort)+
    `<div class="tr-list panel-box">${head("tr-motif",["Motif","Accuracy","Avg","Gain","Mistakes",""])}
    ${rows.map(({key,r,gain,resolved,missed})=>`<div class="tr-row tr-motif">
      <b>${trackName(key)}${sort===1?small(missed+" failures"):""}</b>
      ${flex(bar(accuracy(r)),rate(r))}${stat("Avg",speed(r))}${stat("Gain",gain==null?"—":signed(gain)+" pp")}
      <div>${fix(null,key)}${small(resolved+" resolved")}</div>
      ${filtered(null,key).some(open)?action(url("/play",{mode:"mistakes",track:key}),"Drill →"):
        key!=="other"?action(playPath("p2_1:"+key),"Drill →"):"—"}</div>`).join("") || "<p>No results yet.</p>"}</div>`;
}

function accuracyPage() {
  const bounds = [0,1200,1500,1800,2100,2400,Infinity];
  const bands = bounds.slice(0,-1).map((low,i)=>{
    const high = bounds[i+1];
    const r = outcomes(states.filter(s=>s.rating>=low && s.rating<high),true);
    return `<div class="tr-row tr-rating"><b>${i===0?"Under 1200":high===Infinity?"2400+":low+"–"+(high-1)}</b>
      ${flex(bar(accuracy(r)),rate(r))}${stat("Avg",speed(r))}${stat("Puzzles",r.total)}</div>`;
  });
  return "<h2>First try by puzzle rating</h2>"+`<div class="panel-box tr-list">
    ${head("tr-rating",["Rating","Clean solves","Avg / correct","Puzzles"])}${bands.join("")}</div>
    <h2>First try ○ → Latest ●</h2>`+panel(phases.flat().map(pack=>{
      const {first,latest} = comparison(filtered(pack));
      return flex(codes[pack]+" "+names[pack],dots(first,latest));
    }).join(""));
}

function stats() {
  const [view,index] = location.hash.slice(1).split("-");
  const tab = Math.max(0,["overview","phase","motif","accuracy"].indexOf(view));
  const selected = /^[0-4]$/.test(index) ? Number(index) : 0;
  const group = Math.min(selected,4);
  let html = buttons("tab",["Overview","By phase & sets","By motif","Accuracy & speed"],tab);
  if (!tab) html += overview();
  if (tab===1) {
    html += buttons("phase",["1. Learning","2.1 Thematic practice",...mixed.map(p=>codes[p]+" "+names[p])],group);
    html += group===0 ? learning(true) : group===1 ? practice(true) : applyPage(mixed[group-2],true);
  }
  if (tab===2) html += motifPage(selected);
  if (tab===3) html += accuracyPage();
  $("tr-content").innerHTML = html;
}

async function prealignment() {
  const rows = await apiJson("/api/collections");
  const items = [...document.querySelectorAll("[data-pre-set]")];
  let next;
  for (const a of items) {
    const d = rows.find(r=>r.key==="pre:"+a.dataset.preSet)?.data;
    if (!d?.count) next ||= a;
    if (d?.active || d?.count) a.insertAdjacentHTML("beforeend",strip(Number(d.count),runSummary(d)));
  }
  if (next) {
    $("pre-merged-cta").href = next.href;
    $("pre-merged-cta").textContent = "Open set "+next.dataset.preSet;
  }
}

async function boot() {
  if (!root) {
    if (document.querySelector("[data-pre-set]")) await prealignment();
    return;
  }
  ({catalog,tables} = await apiJson("/api/training"+(page==="stats"?"?history=1":"")));
  states = tables.puzzle_state.filter(s=>Object.hasOwn(catalog.puzzles,s.puzzle_id) && Object.hasOwn(catalog.totals,s.pack)).map(s=>{
    const [rating,motif] = catalog.puzzles[s.puzzle_id];
    return {...s,rating,motif};
  });
  rating = Number(tables.meta.find(r=>r.key==="user_rating")?.value||1500);
  runs = tables.collections.filter(({key})=>{
    const [pack,part] = key.split(":");
    if (!Object.hasOwn(catalog.totals,pack) || key.split(":").length>2) return false;
    if (pack==="p2_1" || pack==="pv_0") return part==="all" || catalog.tracks.some(t=>t.key===part);
    return !part || (/^[1-9][0-9]*$/.test(part) && !!catalog.sets[pack]?.[Number(part)-1]);
  }).sort((a,b)=>String(b.data.updated_at||b.data.active?.started_at||"").localeCompare(
    String(a.data.updated_at||a.data.active?.started_at||"")));
  for (const r of runs) byKey.set(r.key,r);
  const completed = new Set(tables.phase0_learn_progress.map(r=>r.example_id));
  const chapters = Object.values(catalog.chapters);
  lessons = {total:chapters.flat().length,done:chapters.flat().filter(id=>completed.has(id)).length,
    chapters:chapters.length,complete:chapters.filter(ids=>ids.length && ids.every(id=>completed.has(id))).length};
  if (page==="home") home();
  if (page==="phase1") $("tr-content").innerHTML = learning();
  if (page==="phase2") $("tr-content").innerHTML = practice();
  if (page==="phase3") {
    const pack = root.dataset.pack;
    if (!pack) {
      $("tr-content").innerHTML = applyHub();
    } else {
      $("tr-content").innerHTML = applyPage(pack);
      if ($("start-pack")) $("start-pack").onclick = () => {
        $("start-pack").disabled = true;
        const row = structuredClone(byKey.get(pack));
        startPack(row,catalog.sets[pack].length);
        save([row]);
      };
    }
  }
  if (page==="review") notebook();
  if (page==="stats") {
    stats();
    window.addEventListener("hashchange",()=>{
      const active = document.activeElement;
      const group = active?.hasAttribute("data-sort") ? "sort" :
        active?.hasAttribute("data-phase") ? "phase" : "tab";
      stats();
      root.querySelector('[data-'+group+'][aria-pressed=true]')?.focus({preventScroll:true});
    });
  }
  root.addEventListener("click",event=>{
    const button = event.target.closest("button");
    if (!button) return;
    const {tab,by,phase,sort,history} = button.dataset;
    if (by!=null) {
      notebook(Number(by));
      root.querySelector('[data-by="'+by+'"]').focus({preventScroll:true});
    }
    if (tab!=null) location.hash=["overview","phase","motif","accuracy"][tab];
    if (phase!=null) location.hash="phase-"+phase;
    if (sort!=null) location.hash="motif-"+sort;
    if (history) showHistory(history);
  });
}

window.addEventListener("pageshow", e => { if (e.persisted) location.reload(); });
boot().catch(error=>{
  if ($("tr-content")) $("tr-content").textContent = "Could not load training results. Reload to retry.";
  window.toast(error.message,true);
  console.error(error);
});
