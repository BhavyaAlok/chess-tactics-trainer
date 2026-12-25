/**
 * Hydrate pre-rendered static HTML pages from IndexedDB when running as a
 * static site (e.g. GitHub Pages).
 */
import {
  clientDashboard,
  clientPackSets,
  clientPhase1Summary,
  clientPreSets,
  clientRating,
  isStaticMode,
  loadStaticMeta,
} from "./backend.js";

function formatPct(fraction) {
  return fraction == null ? "—" : `${(fraction * 100).toFixed(1)}%`;
}

function hydrateSidebarRating() {
  const rating = clientRating();
  window.CTP.rating = rating;
  const chip = document.getElementById("sidebar-rating-value");
  if (chip) chip.textContent = String(rating);
}

function hydrateHome(meta) {
  const d = clientDashboard(meta);
  const p1 = clientPhase1Summary(meta);

  const setText = (id, text) => {
    const el = document.getElementById(id);
    if (el) el.textContent = text;
  };
  setText("home-rating-value", String(d.rating));
  setText("home-attempted", String(d.attempted));
  setText("home-stat-solved", String(d.solved));
  setText("home-stat-accuracy", formatPct(d.accuracy));
  setText("home-stat-mistakes", String(d.mistakes));
  setText("home-resolved", String(d.resolved));

  const phase1Done =
    p1.learn_completed +
    (p1.per_pack.p1_tagged?.attempted || 0) +
    (p1.per_pack.p1_mixed?.attempted || 0);
  const phase2Done = d.per_pack.p2_1?.attempted || 0;
  const phase3Done =
    (d.per_pack.p3_1?.attempted || 0) +
    (d.per_pack.p3_2?.attempted || 0) +
    (d.per_pack.p3_3?.attempted || 0);

  document.querySelectorAll("[data-home-card]").forEach((card) => {
    const key = card.dataset.homeCard;
    const total = Number(card.dataset.total || 0);
    const covered =
      key === "phase1"
        ? phase1Done
        : key === "phase2"
          ? phase2Done
          : key === "phase3"
            ? phase3Done
            : d.per_pack[key]?.attempted || 0;
    const pct = total ? Math.round((covered / total) * 100) : 0;
    const coveredEl = card.querySelector("[data-card-coverage]");
    const pctEl = card.querySelector("[data-card-pct]");
    const barEl = card.querySelector("[data-card-bar]");
    if (coveredEl) coveredEl.textContent = `${covered} / ${total} covered`;
    if (pctEl) pctEl.textContent = `${pct}%`;
    if (barEl) barEl.style.width = `${pct}%`;
  });
}

function hydratePhase1(meta) {
  const p1 = clientPhase1Summary(meta);

  const updateStage = (key, solved, total, mistakes, startLabel, contLabel) => {
    const card = document.querySelector(`[data-p1-stage="${key}"]`);
    if (!card) return;
    const realTotal = total || Number(card.dataset.total || 0);
    const pct = realTotal ? (solved / realTotal) * 100 : 0;
    const countEl = card.querySelector("[data-stage-count]");
    const barEl = card.querySelector("[data-stage-bar]");
    const ctaEl = card.querySelector("[data-stage-cta]");
    if (countEl) countEl.textContent = `${solved} / ${realTotal}`;
    if (barEl) barEl.style.width = `${pct}%`;
    if (ctaEl) ctaEl.textContent = solved ? contLabel : startLabel;
  };

  const learnTotal = (meta.phase1_summary || []).reduce((acc, c) => acc + (c.example_count || 0), 0);
  updateStage("learn", p1.learn_completed, learnTotal, 0, "Browse", "Continue");
  const tagged = p1.per_pack.p1_tagged || { solved: 0, total: 50, mistakes: 0 };
  updateStage("p1_tagged", tagged.solved, tagged.total, tagged.mistakes, "Start", "Continue");
  const mixed = p1.per_pack.p1_mixed || { solved: 0, total: 100, mistakes: 0 };
  updateStage("p1_mixed", mixed.solved, mixed.total, mixed.mistakes, "Start", "Continue");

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

function hydratePhase2(meta) {
  const d = clientDashboard(meta);
  const merged = d.per_pack.p2_1 || { solved: 0, total: meta.pack_totals?.p2_1 || 0, mistakes: 0 };
  const pct = merged.total ? (merged.solved / merged.total) * 100 : 0;

  const metaEl = document.getElementById("phase2-merged-meta");
  if (metaEl) {
    metaEl.textContent = `${merged.solved} solved · ${merged.mistakes} to fix`;
  }
  const countEl = document.getElementById("phase2-merged-count");
  if (countEl) countEl.textContent = `${merged.solved} / ${merged.total}`;
  const pctEl = document.getElementById("phase2-merged-pct");
  if (pctEl) pctEl.textContent = `${Math.round(pct)}%`;
  const barEl = document.getElementById("phase2-merged-bar");
  if (barEl) barEl.style.width = `${pct}%`;
  const ctaEl = document.getElementById("phase2-merged-cta");
  if (ctaEl) ctaEl.textContent = merged.solved ? "Continue" : "Start";

  document.querySelectorAll("[data-p2-track]").forEach((card) => {
    const key = card.dataset.p2Track;
    const count = Number(card.dataset.count || 0);
    const prog = d.per_track[key] || { solved: 0, mistakes: 0 };
    const trackPct = count ? (prog.solved / count) * 100 : 0;
    const rangeEl = card.querySelector("[data-track-range]");
    const barEl2 = card.querySelector("[data-track-bar]");
    if (rangeEl) {
      const fixHtml = prog.mistakes
        ? ` · <span style="color:var(--red)">${prog.mistakes} to fix</span>`
        : "";
      rangeEl.innerHTML = `${prog.solved} solved${fixHtml}`;
    }
    if (barEl2) barEl2.style.width = `${trackPct}%`;
  });
}

async function hydratePhase3(meta) {
  const d = clientDashboard(meta);
  document.querySelectorAll("[data-p3-section]").forEach((card) => {
    const pack = card.dataset.p3Section;
    const total = Number(card.dataset.total || 0);
    const solved = d.per_pack[pack]?.solved || 0;
    const pct = total ? (solved / total) * 100 : 0;
    const countEl = card.querySelector("[data-p3-count]");
    const barEl = card.querySelector("[data-p3-bar]");
    if (countEl) countEl.textContent = `${solved} / ${total}`;
    if (barEl) barEl.style.width = `${pct}%`;
  });

  const firstSetCard = document.querySelector("[data-p3-pack]");
  if (!firstSetCard) return;
  const pack = firstSetCard.dataset.p3Pack;
  const sets = await clientPackSets(pack);
  const merged = sets.reduce(
    (acc, s) => {
      acc.total += s.count;
      acc.solved += s.solved;
      return acc;
    },
    { total: 0, solved: 0 },
  );
  const pct = merged.total ? (merged.solved / merged.total) * 100 : 0;
  const info = document.getElementById("p3-overview");
  if (info) info.textContent = merged.solved + " solved · " +
    sets.reduce((n,s) => n+s.mistakes,0) + " to fix · " + sets.length + " sets";
  const countEl = document.getElementById("p3-merged-count");
  if (pack === "p3_1" && countEl) countEl.textContent = `${merged.solved} / ${merged.total}`;
  const pctEl = document.getElementById("p3-merged-pct");
  if (pack === "p3_1" && pctEl) pctEl.textContent = `${Math.round(pct)}%`;
  const barEl = document.getElementById("p3-merged-bar");
  if (pack === "p3_1" && barEl) barEl.style.width = `${pct}%`;
  document.querySelectorAll("[data-p3-set]").forEach((card) => {
    const number = Number(card.dataset.p3Set || 0);
    const info = sets.find((s) => s.number === number);
    if (!info) return;
    const setPct = info.count ? (info.solved / info.count) * 100 : 0;
    const rangeEl = card.querySelector("[data-p3-set-range]");
    const barEl2 = card.querySelector("[data-p3-set-bar]");
    if (rangeEl) {
      const fixHtml = info.mistakes
        ? ` · <span style="color:var(--red)">${info.mistakes} to fix</span>`
        : "";
      rangeEl.innerHTML = `${info.solved} / ${info.count} solved${fixHtml}`;
    }
    if (barEl2) barEl2.style.width = `${setPct}%`;
  });
}

async function bootStaticHydration() {
  if (!isStaticMode()) return;
  hydrateSidebarRating();
  const page = document.body?.dataset?.page;
  if (document.getElementById("trainer") || !page || page === "play" || page === "settings" || page === "analysis") {
    return;
  }
  const meta = await loadStaticMeta();
  if (page === "home") hydrateHome(meta);
  else if (page === "phase1") hydratePhase1(meta);
  else if (page === "pre") await hydratePrealignment();
  else if (page === "phase2") hydratePhase2(meta);
  else if (page === "phase3") await hydratePhase3(meta);
}

bootStaticHydration();
