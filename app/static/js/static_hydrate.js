/**
 * Hydrate pre-rendered static HTML pages from IndexedDB when running as a
 * static site (e.g. GitHub Pages).
 */
import {
  clientPhase1Summary,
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

async function bootStaticHydration() {
  if (!isStaticMode()) return;
  hydrateSidebarRating();
  if (document.querySelector("[data-p1-learn-track]")) {
    hydratePhase1(await loadStaticMeta());
  }
}

bootStaticHydration();
