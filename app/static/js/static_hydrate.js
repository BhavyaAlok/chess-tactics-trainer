/**
 * Hydrate pre-rendered static HTML pages from IndexedDB when running as a
 * static site (e.g. GitHub Pages).
 */
import {
  clientPhase1Summary,
  clientPreSets,
  clientRating,
  isStaticMode,
  loadStaticMeta,
} from "./backend.js";

function hydrateSidebarRating() {
  const rating = clientRating();
  window.CTP.rating = rating;
  const chip = document.getElementById("sidebar-rating-value");
  if (chip) chip.textContent = String(rating);
}

function hydratePhase1(meta) {
  const p1 = clientPhase1Summary(meta);
  document.querySelectorAll("[data-p1-learn-track]").forEach((card) => {
    const track = card.dataset.p1LearnTrack;
    const total = Number(card.dataset.exampleCount || 0);
    const done = p1.completed_by_chapter[track]?.size || 0;
    const pct = total ? (done / total) * 100 : 0;
    const rangeEl = card.querySelector("[data-p1-range]");
    const barEl = card.querySelector("[data-p1-bar]");
    if (rangeEl) rangeEl.textContent = `${done} / ${total} examples`;
    if (barEl) barEl.style.width = `${pct}%`;
  });
}

async function hydratePrealignment() {
  const sets = await clientPreSets();

  const setText = (id, text) => {
    const el = document.getElementById(id);
    if (el) el.textContent = text;
  };
  const merged = sets.reduce(
    (acc, s) => {
      acc.total += s.count;
      acc.solved += s.solved;
      acc.attempted += s.attempted;
      acc.mistakes += s.mistakes;
      return acc;
    },
    { total: 0, solved: 0, attempted: 0, mistakes: 0 },
  );
  const pct = merged.total ? (merged.solved / merged.total) * 100 : 0;
  setText("pre-merged-count", `${merged.solved} / ${merged.total}`);
  setText("pre-merged-pct", `${Math.round(pct)}%`);
  const bar = document.getElementById("pre-merged-bar");
  if (bar) bar.style.width = `${pct}%`;

  document.querySelectorAll("[data-pre-set]").forEach((card) => {
    const number = Number(card.dataset.preSet || 0);
    const info = sets.find((s) => s.number === number);
    if (!info) return;
    const setPct = info.count ? (info.solved / info.count) * 100 : 0;
    const rangeEl = card.querySelector("[data-pre-set-range]");
    const barEl = card.querySelector("[data-pre-set-bar]");
    if (rangeEl) {
      const fixHtml = info.mistakes
        ? ` · <span style="color:var(--red)">${info.mistakes} to fix</span>`
        : "";
      rangeEl.innerHTML = `${info.solved} / ${info.count} solved${fixHtml} · 10:00 each`;
    }
    if (barEl) barEl.style.width = `${setPct}%`;
  });
}

async function bootStaticHydration() {
  if (!isStaticMode()) return;
  hydrateSidebarRating();
  if (document.querySelector("[data-p1-learn-track]")) hydratePhase1(await loadStaticMeta());
  if (document.querySelector("[data-pre-set]")) await hydratePrealignment();
}

bootStaticHydration();
