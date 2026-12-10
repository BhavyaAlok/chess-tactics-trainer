/**
 * Hydrate pre-rendered static HTML pages from localStorage when running as a
 * static site (e.g. GitHub Pages).
 */
import {
  appUrl,
  clientDashboard,
  clientMistakeAndSolvedRows,
  clientPackSets,
  clientPhase1Summary,
  clientPreSets,
  clientRating,
  isStaticMode,
  loadStaticMeta,
  lookupPuzzle,
  setLabel,
} from "./backend.js";

function escapeHtml(value) {
  return String(value ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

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
  setText("home-due-count", String(d.due));
  setText("home-stat-solved", String(d.solved));
  setText("home-stat-accuracy", formatPct(d.accuracy));
  setText("home-stat-mistakes", String(d.mistakes));
  setText("home-stat-mastered", String(d.mastered));

  const dueBtn = document.getElementById("home-due-btn");
  if (dueBtn) {
    dueBtn.textContent = `Review ${d.due} due`;
    dueBtn.classList.toggle("hidden", !d.due);
  }

  const phase1Done =
    p1.learn_completed +
    (p1.per_pack.p1_tagged?.solved || 0) +
    (p1.per_pack.p1_mixed?.solved || 0);
  const phase2Done = d.per_pack.p2_1?.solved || 0;
  const phase3Done =
    (d.per_pack.p3_1?.solved || 0) +
    (d.per_pack.p3_2?.solved || 0) +
    (d.per_pack.p3_3?.solved || 0);

  document.querySelectorAll("[data-home-card]").forEach((card) => {
    const key = card.dataset.homeCard;
    const total = Number(card.dataset.total || 0);
    const solved =
      key === "phase1"
        ? phase1Done
        : key === "phase2"
          ? phase2Done
          : key === "phase3"
            ? phase3Done
            : d.per_pack[key]?.solved || 0;
    const pct = total ? Math.round((solved / total) * 100) : 0;
    const solvedEl = card.querySelector("[data-card-solved]");
    const pctEl = card.querySelector("[data-card-pct]");
    const barEl = card.querySelector("[data-card-bar]");
    if (solvedEl) solvedEl.textContent = `${solved} solved`;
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

  const next = sets.find((s) => s.solved < s.count) || sets[0];
  const cta = document.getElementById("pre-merged-cta");
  if (cta && next) {
    cta.href = appUrl(`/play?pack=pre&set=${next.number}`);
    cta.textContent = merged.solved
      ? `Continue set ${next.number}`
      : "Start set 1";
  }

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
  const countEl = document.getElementById("p3-merged-count");
  if (countEl) countEl.textContent = `${merged.solved} / ${merged.total}`;
  const pctEl = document.getElementById("p3-merged-pct");
  if (pctEl) pctEl.textContent = `${Math.round(pct)}%`;
  const barEl = document.getElementById("p3-merged-bar");
  if (barEl) barEl.style.width = `${pct}%`;
  const next = sets.find((s) => s.solved < s.count) || sets[0];
  const cta = document.getElementById("p3-merged-cta");
  if (cta && next) {
    cta.href = appUrl(`/play?pack=${pack}&set=${next.number}`);
    const label = setLabel(pack, next.number);
    cta.textContent = `${merged.solved ? "Continue" : "Start"} ${label === "Starter Set" ? "the Starter Set" : label.toLowerCase()}`;
  }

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

function packBadgeClass(pack) {
  if (pack === "p2_1") return "green";
  if (pack === "p3_1" || pack === "p3_2" || pack === "p1_tagged") return "blue";
  return "purple";
}

async function hydrateReview(meta) {
  const d = clientDashboard(meta);
  const setText = (id, text) => {
    const el = document.getElementById(id);
    if (el) el.textContent = text;
  };
  setText("rev-stat-mistakes", String(d.mistakes));
  setText("rev-stat-due", String(d.due));
  setText("rev-stat-solved", String(d.solved));
  setText("rev-stat-mastered", String(d.mastered));

  const root = document.getElementById("review-lists-root");
  if (!root) return;
  const { mistakes, solved } = clientMistakeAndSolvedRows(meta);
  const labels = meta.track_labels || {};

  const enrich = async (rows) =>
    Promise.all(
      rows.map(async (r) => {
        const p = await lookupPuzzle(r.puzzle_id);
        return {
          ...r,
          themes: p?.themes || [],
          track_label: p?.track ? labels[p.track] || p.track : null,
        };
      }),
    );

  const [enrichedMistakes, enrichedSolved] = await Promise.all([
    enrich(mistakes),
    enrich(solved),
  ]);

  let html = "";
  if (enrichedMistakes.length) {
    const rowsHtml = enrichedMistakes
      .map((m) => {
        const motifHtml =
          m.pack === "p2_1" || m.pack === "p1_tagged"
            ? `<div class="theme-list">${m.themes
                .slice(0, 3)
                .map((t) => `<span class="theme">${escapeHtml(t)}</span>`)
                .join("")}</div>${
                m.track_label
                  ? `<div class="tiny muted" style="margin-top:3px">${escapeHtml(m.track_label)}</div>`
                  : ""
              }`
            : `<span class="tiny muted">hidden until solved</span>`;
        const ratingText = m.pack === "p3_3" && !m.solved ? "—" : m.rating;
        return `<tr>
          <td class="mono">${escapeHtml(m.puzzle_id)}</td>
          <td><span class="badge ${packBadgeClass(m.pack)}">${escapeHtml(String(m.pack).toUpperCase())}</span></td>
          <td>${motifHtml}</td>
          <td class="num">${escapeHtml(ratingText)}</td>
          <td class="num">${m.wrong_moves || 0}</td>
          <td class="num">${m.box || 0}</td>
          <td class="tiny muted">${escapeHtml(String(m.last_seen_at || "").slice(0, 10))}</td>
          <td><a class="btn sm" href="${escapeHtml(appUrl(`/play?mode=mistakes&start=${encodeURIComponent(m.puzzle_id)}`))}">Retry</a></td>
        </tr>`;
      })
      .join("");
    html += `
      <h2 style="font-size:18px; margin-bottom:10px">Unsolved mistakes</h2>
      <div class="panel-box" style="padding: 8px 10px; overflow-x: auto; margin-bottom: 22px">
        <table class="table">
          <thead><tr><th>Puzzle</th><th>Part</th><th>Motif</th><th>Rating</th><th>Wrong moves</th><th>Box</th><th>Last seen</th><th></th></tr></thead>
          <tbody>${rowsHtml}</tbody>
        </table>
      </div>`;
  } else {
    html += `
      <div class="panel-box" style="text-align:center; padding: 36px 20px; margin-bottom: 22px">
        <h2>No mistakes logged.</h2>
        <p class="muted small" style="margin: 8px 0 18px">Keep it that way. Or pick a 2.1 track to drill.</p>
        <a class="btn primary" href="${escapeHtml(appUrl("/phase2"))}">Browse 2. Practice</a>
      </div>`;
  }

  if (enrichedSolved.length) {
    const solvedHtml = enrichedSolved
      .map((s) => {
        const href =
          s.pack === "p2_1" && s.track
            ? appUrl(`/play?pack=p2_1&track=${encodeURIComponent(s.track)}&start=${encodeURIComponent(s.puzzle_id)}`)
            : appUrl(`/play?mode=solved&start=${encodeURIComponent(s.puzzle_id)}`);
        const bestTime = s.best_time_ms ? `${(s.best_time_ms / 1000).toFixed(1)}s` : "—";
        return `<tr>
          <td class="mono">${escapeHtml(s.puzzle_id)}</td>
          <td><span class="badge ${packBadgeClass(s.pack)}">${escapeHtml(String(s.pack).toUpperCase())}</span></td>
          <td>
            ${s.track_label ? `<div class="small">${escapeHtml(s.track_label)}</div>` : ""}
            <div class="theme-list" style="margin-top:3px">${s.themes
              .slice(0, 3)
              .map((t) => `<span class="theme">${escapeHtml(t)}</span>`)
              .join("")}</div>
          </td>
          <td class="num">${escapeHtml(s.rating)}</td>
          <td class="num">${bestTime}</td>
          <td class="num">${s.box || 0}</td>
          <td class="tiny muted">${escapeHtml(String(s.last_seen_at || "").slice(0, 10))}</td>
          <td><a class="btn sm" href="${escapeHtml(href)}">Replay</a></td>
        </tr>`;
      })
      .join("");
    html += `
      <h2 style="font-size:18px; margin-bottom:10px">Solved puzzles (${enrichedSolved.length})</h2>
      <div class="panel-box" style="padding: 8px 10px; overflow-x: auto">
        <table class="table">
          <thead><tr><th>Puzzle</th><th>Part</th><th>Track / Motifs</th><th>Rating</th><th>Best time</th><th>Box</th><th>Last seen</th><th></th></tr></thead>
          <tbody>${solvedHtml}</tbody>
        </table>
      </div>`;
  }
  root.innerHTML = html;
}

function hydrateStats(meta) {
  const d = clientDashboard(meta);
  const labels = meta.track_labels || {};
  const trackTotals = {};
  for (const [k, t] of Object.entries(meta.track_meta || {})) {
    trackTotals[k] = t.count || 0;
  }

  const setText = (id, text) => {
    const el = document.getElementById(id);
    if (el) el.textContent = text;
  };
  setText("stats-n-solved", String(d.solved));
  setText("stats-n-attempts", String(d.attempts));
  setText("stats-n-accuracy", formatPct(d.accuracy));
  setText("stats-n-mistakes", String(d.mistakes));
  setText("stats-n-time", `${Math.floor(d.total_time_ms / 60000)}m`);

  const ratingBox = document.getElementById("stats-rating-box");
  if (ratingBox) {
    if (d.rating_history.length) {
      ratingBox.innerHTML = `
        <h2>Rating history</h2>
        <svg class="chart" id="rating-chart" viewBox="0 0 640 180" preserveAspectRatio="none" role="img" aria-label="Rating history"></svg>
        <div class="small muted" style="margin-top: 8px">Current <b class="mono" style="color:var(--accent)">${d.rating}</b> · ${d.rating_history.length} rated puzzles</div>`;
      window.CTP_RENDER_RATING_CHART?.(d.rating_history);
    } else {
      ratingBox.innerHTML = `
        <h2>Rating history</h2>
        <p class="muted small" style="padding: 36px 0; text-align: center">Solve a new puzzle to start the rating graph.</p>`;
    }
  }

  const partsBox = document.getElementById("stats-parts-box");
  if (partsBox) {
    const phaseRows = [
      ["p2_1", "2.1 · Thematic Practice", ""],
      ["p3_1", "3.1 · Daily Mixed Sets", "blue"],
      ["p3_2", "3.2 · Mixed Ladder", "blue"],
      ["p3_3", "3.3 · Final Practice Test", "purple"],
    ]
      .map(([key, label, cls]) => {
        const p = d.per_pack[key] || { solved: 0, total: 0, attempted: 0, mistakes: 0, revealed: 0 };
        const pct = p.total ? (p.solved / p.total) * 100 : 0;
        return `
      <div style="margin-bottom: 15px">
        <div class="progress-row"><span>${label}</span><span class="mono">${p.solved} / ${p.total}</span></div>
        <div class="bar ${cls}"><span style="width: ${pct}%"></span></div>
        <div class="tiny muted" style="margin-top: 4px">${p.attempted} seen · ${p.mistakes} to fix · ${p.revealed} revealed</div>
      </div>`;
      })
      .join("");
    partsBox.innerHTML = `
      <h2>Phases</h2>
      ${phaseRows}
      <div class="divider" style="margin: 16px 0"></div>
      <div class="small muted">First-try rate <b class="mono" style="color:var(--text)">${formatPct(d.first_try_rate)}</b> · mastered <b class="mono" style="color:var(--text)">${d.mastered}</b> · due <b class="mono" style="color:var(--text)">${d.due}</b></div>`;
  }

  const tracksBox = document.getElementById("stats-tracks-box");
  if (tracksBox) {
    const keys = Object.keys(d.per_track).sort();
    if (keys.length) {
      const rows = keys
        .map((key) => {
          const p = d.per_track[key];
          const total = trackTotals[key] || 0;
          const pct = total ? (p.solved / total) * 100 : 0;
          const fix = p.mistakes ? `<span style="color:var(--red)">${p.mistakes}</span>` : "0";
          return `<tr>
            <td>${escapeHtml(labels[key] || key)}</td>
            <td class="num">${p.attempted}</td>
            <td class="num">${p.solved}</td>
            <td class="num">${fix}</td>
            <td style="min-width: 160px"><div class="bar"><span style="width: ${pct}%"></span></div></td>
          </tr>`;
        })
        .join("");
      tracksBox.innerHTML = `
        <h2>Part 1 tracks</h2>
        <div style="overflow-x:auto">
          <table class="table">
            <thead><tr><th>Track</th><th>Seen</th><th>Solved</th><th>To fix</th><th>Progress</th></tr></thead>
            <tbody>${rows}</tbody>
          </table>
        </div>`;
    } else {
      tracksBox.innerHTML = `<h2>Part 1 tracks</h2><p class="muted small">No Part 1 attempts yet.</p>`;
    }
  }

  const sessionsBox = document.getElementById("stats-sessions-box");
  if (sessionsBox) {
    if (d.sessions.length) {
      const rows = d.sessions
        .map(
          (s) => `<tr>
          <td class="tiny muted">${escapeHtml(String(s.ended_at || "").slice(0, 16).replace("T", " "))}</td>
          <td>${
            s.pack
              ? `<span class="badge">${escapeHtml(s.pack)}</span>`
              : `<span class="badge">review</span>`
          } ${s.track ? `<span class="tiny muted">${escapeHtml(s.track)}</span>` : ""}</td>
          <td class="num">${s.solved}/${s.total}</td>
          <td class="num">${s.first_try}</td>
        </tr>`,
        )
        .join("");
      sessionsBox.innerHTML = `
        <h2>Recent sessions</h2>
        <table class="table">
          <thead><tr><th>When</th><th>Set</th><th>Solved</th><th>First try</th></tr></thead>
          <tbody>${rows}</tbody>
        </table>`;
    } else {
      sessionsBox.innerHTML = `<h2>Recent sessions</h2><p class="muted small">No completed sessions yet.</p>`;
    }
  }

  const recentBox = document.getElementById("stats-recent-box");
  if (recentBox) {
    if (d.recent.length) {
      const rows = d.recent
        .map((a) => {
          const badge =
            a.result === "solved"
              ? `<span class="badge green">solved</span>`
              : a.result === "revealed"
                ? `<span class="badge yellow">revealed</span>`
                : `<span class="badge red">${escapeHtml(a.result)}</span>`;
          const ms = a.time_ms ?? a.elapsed_ms;
          const timeStr = ms ? `${(ms / 1000).toFixed(1)}s` : "—";
          return `<tr>
            <td class="mono tiny">${escapeHtml(a.puzzle_id)}</td>
            <td>${badge} ${a.first_try ? `<span class="tiny muted">first try</span>` : ""}</td>
            <td class="num tiny">${timeStr}</td>
          </tr>`;
        })
        .join("");
      recentBox.innerHTML = `
        <h2>Recent attempts</h2>
        <table class="table">
          <thead><tr><th>Puzzle</th><th>Result</th><th>Time</th></tr></thead>
          <tbody>${rows}</tbody>
        </table>`;
    } else {
      recentBox.innerHTML = `<h2>Recent attempts</h2><p class="muted small">No attempts yet.</p>`;
    }
  }
}

async function bootStaticHydration() {
  if (!isStaticMode()) return;
  hydrateSidebarRating();
  const page = document.body?.dataset?.page;
  if (!page || page === "play" || page === "settings" || page === "analysis") {
    return;
  }
  const meta = await loadStaticMeta();
  if (page === "home") hydrateHome(meta);
  else if (page === "phase1") hydratePhase1(meta);
  else if (page === "pre") await hydratePrealignment();
  else if (page === "phase2") hydratePhase2(meta);
  else if (page === "phase3") await hydratePhase3(meta);
  else if (page === "review") await hydrateReview(meta);
  else if (page === "stats") hydrateStats(meta);
}

bootStaticHydration();
