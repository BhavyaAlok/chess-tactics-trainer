import { apiJson } from "./backend.js";
import { accuracy, runSummary } from "./runs.js";
import { mountVisualizeDemo } from "./visualize_demo.js";

function doneCount(data, total) {
  if (data?.active) return Object.keys(data.active.results).length;
  return data?.count ? total : 0;
}

function applyRow(el, row) {
  const total = Number(el.dataset.total || 0);
  const d = row?.data;
  const done = doneCount(d, total);
  const pct = total ? Math.min(100, (done / total) * 100) : 0;
  const bar = el.querySelector(".tr-bar span");
  if (bar) bar.style.width = `${pct}%`;
  const pctEl = el.querySelector(".tr-pct");
  if (pctEl) pctEl.textContent = `${done}/${total}`;
  const accEl = el.querySelector(".tr-acc");
  if (accEl) {
    const rate = accuracy(runSummary(d));
    accEl.textContent = rate == null ? "—" : `${Math.round(rate * 100)}%`;
  }
  const btn = el.querySelector("a.btn, .tr-set-badge");
  if (btn) {
    if (d?.active) {
      btn.textContent = "Resume";
      btn.classList.add(btn.classList.contains("btn") ? "primary" : "blue");
    } else if (d?.count) {
      btn.textContent = "Rerun";
      if (btn.classList.contains("badge")) btn.classList.add("green");
    }
  }
  return done;
}

async function hydrate() {
  const howto = document.getElementById("v-howto");
  if (howto) {
    let demo = null;
    howto.addEventListener("toggle", () => {
      if (howto.open) {
        if (!demo) demo = mountVisualizeDemo(document.getElementById("v-hub-demo"));
        demo?.play();
      } else {
        demo?.pause();
      }
    });
  }
  let rows = [];
  try {
    rows = await apiJson("/api/collections");
  } catch {
    return;
  }
  const byKey = new Map(rows.map((r) => [r.key, r]));

  document.querySelectorAll("[data-vkey]").forEach((el) => {
    applyRow(el, byKey.get(el.dataset.vkey));
  });
  document.querySelectorAll(".tr-band[data-band]").forEach((band) => {
    const sets = [...band.querySelectorAll("[data-vkey]")];
    const total = sets.reduce((sum, el) => sum + Number(el.dataset.total || 0), 0);
    const done = sets.reduce(
      (sum, el) => sum + doneCount(byKey.get(el.dataset.vkey)?.data, Number(el.dataset.total || 0)),
      0,
    );
    const bar = band.querySelector(".tr-range .tr-bar span");
    if (bar) bar.style.width = `${total ? (done / total) * 100 : 0}%`;
    const label = band.querySelector(".tr-band-pct");
    if (label) label.textContent = `${done}/${total}`;
  });

  const totalsEl = document.getElementById("visualize-totals");
  if (totalsEl) {
    let totalsMap = {};
    try {
      totalsMap = JSON.parse(totalsEl.textContent || "{}");
    } catch {
      totalsMap = {};
    }
    for (const [prefix, packPrefix] of [["v0", "pv_0:"], ["v1", "pv_1:"]]) {
      const entries = Object.entries(totalsMap).filter(([k]) => k.startsWith(packPrefix));
      const total = entries.reduce((s, [, n]) => s + Number(n || 0), 0);
      const done = entries.reduce((s, [key, n]) => s + doneCount(byKey.get(key)?.data, Number(n || 0)), 0);
      const frac = total ? done / total : 0;
      const pctEl = document.getElementById(prefix + "-card-pct");
      const covEl = document.getElementById(prefix + "-card-cov");
      const barEl = document.getElementById(prefix + "-card-bar");
      if (pctEl) pctEl.textContent = `${Math.round(frac * 100)}%`;
      if (covEl) covEl.textContent = `${done} / ${total} covered`;
      if (barEl) barEl.style.width = `${frac * 100}%`;
    }
  }
}

hydrate();
