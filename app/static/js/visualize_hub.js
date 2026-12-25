import { apiJson } from "./backend.js";
import { accuracy, runSummary } from "./runs.js";
import { mountVisualizeDemo } from "./visualize_demo.js";

function applyRow(el, row) {
  const total = Number(el.dataset.total || 0);
  const d = row?.data;
  const active = d?.active;
  const doneCount = active ? Object.keys(active.results).length : (d?.count ? total : 0);
  const pct = total ? Math.min(100, (doneCount / total) * 100) : 0;
  const bar = el.querySelector(".tr-bar span");
  if (bar) bar.style.width = `${pct}%`;
  const pctEl = el.querySelector(".tr-pct");
  if (pctEl) pctEl.textContent = `${doneCount}/${total}`;
  const accEl = el.querySelector(".tr-acc");
  if (accEl) {
    const summary = runSummary(d);
    const rate = accuracy(summary);
    accEl.textContent = rate == null ? "—" : `${Math.round(rate * 100)}%`;
  }
  const btn = el.querySelector("a.btn, .tr-set-badge");
  if (btn) {
    if (active) {
      btn.textContent = "Resume";
      if (btn.classList.contains("btn")) btn.classList.add("primary");
      else btn.classList.add("blue");
    } else if (d?.count) {
      btn.textContent = "Rerun";
      if (btn.classList.contains("badge")) btn.classList.add("green");
    }
  }
  return doneCount;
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

  // Subpage rows and rating-band accordions (/visualize/0, /visualize/1)
  document.querySelectorAll("[data-vkey]").forEach((el) => {
    applyRow(el, byKey.get(el.dataset.vkey));
  });
  document.querySelectorAll(".tr-band[data-band]").forEach((band) => {
    const sets = [...band.querySelectorAll("[data-vkey]")];
    const total = sets.reduce((sum, el) => sum + Number(el.dataset.total || 0), 0);
    const done = sets.reduce((sum, el) => {
      const d = byKey.get(el.dataset.vkey)?.data;
      if (d?.active) return sum + Object.keys(d.active.results).length;
      if (d?.count) return sum + Number(el.dataset.total || 0);
      return sum;
    }, 0);
    const bar = band.querySelector(".tr-range .tr-bar span");
    if (bar) bar.style.width = `${total ? (done / total) * 100 : 0}%`;
    const label = band.querySelector(".tr-band-pct");
    if (label) label.textContent = `${done}/${total}`;
  });

  // Hub overview cards (/visualize)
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
      const done = entries.reduce((s, [key, n]) => {
        const d = byKey.get(key)?.data;
        if (d?.active) return s + Object.keys(d.active.results).length;
        if (d?.count) return s + Number(n || 0);
        return s;
      }, 0);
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
