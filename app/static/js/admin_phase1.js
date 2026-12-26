import { readSettings } from "./settings.js";
import {
  buildStepFrames,
  clearAnnotations,
  createBoard,
  drawAnnotations,
} from "./board_utils.js";

const data = JSON.parse(document.getElementById("admin-phase1-data").textContent);
const settings = readSettings();
const listEl = document.getElementById("concept-editor-list");
const countEl = document.getElementById("concept-count");

function formatArrows(arrows = []) {
  return arrows.map((a) => `${a.from}->${a.to}:${a.kind || "success"}`).join(", ");
}

function parseArrows(raw) {
  const out = [];
  for (const part of String(raw || "").split(",")) {
    const token = part.trim();
    if (!token) continue;
    const [pair, kind] = token.split(":");
    const [from, to] = (pair || "").split("->").map((s) => s.trim().toLowerCase());
    if (from && to) out.push({ from, to, kind: (kind || "success").trim() });
  }
  return out;
}

function formatMarkers(markers = []) {
  return markers.map((m) => `${m.sq}:${m.kind || "framePrimary"}`).join(", ");
}

function parseMarkers(raw) {
  const out = [];
  for (const part of String(raw || "").split(",")) {
    const token = part.trim();
    if (!token) continue;
    const [sq, kind] = token.split(":");
    if (sq && sq.trim()) out.push({ sq: sq.trim().toLowerCase(), kind: (kind || "framePrimary").trim() });
  }
  return out;
}

function updateCount() {
  if (countEl) countEl.textContent = String(listEl.children.length);
}

function createConceptCard(concept) {
  const card = document.createElement("article");
  card.className = "panel-box admin-concept-card";
  card.innerHTML = `
    <div class="concept-board-col">
      <div class="mini-board-shell">
        <div class="mini-board js-board"></div>
      </div>
      <div class="board-toolbar">
        <span class="badge js-step-label">Start</span>
        <div class="move-nav">
          <button class="btn sm ghost js-nav" data-nav="first" type="button">⏮</button>
          <button class="btn sm ghost js-nav" data-nav="prev" type="button">◀</button>
          <button class="btn sm ghost js-nav" data-nav="next" type="button">▶</button>
          <button class="btn sm ghost js-nav" data-nav="last" type="button">⏭</button>
        </div>
      </div>
      <div class="btn-row">
        <button class="btn sm ghost js-sync-ann" type="button" title="Copy right-click arrows/circles from board into the fields">Sync drawn arrows</button>
        <a class="btn sm ghost js-lichess-edit" target="_blank" rel="noopener noreferrer">Lichess editor ↗</a>
      </div>
      <p class="tiny muted">Right-click drag on the board to draw arrows (Alt blue, Shift red); right-click a square to mark it.</p>
    </div>
    <div class="admin-form-grid">
      <div class="field">
        <label>Concept title</label>
        <input type="text" class="js-title">
      </div>
      <div class="field">
        <label>Review status</label>
        <select class="js-status">
          <option value="draft">Draft</option>
          <option value="approved">Approved</option>
        </select>
      </div>
      <div class="field wide">
        <label>Summary</label>
        <textarea rows="2" class="js-summary"></textarea>
      </div>
      <div class="field wide">
        <label>Bullets (one per line)</label>
        <textarea rows="2" class="js-bullets"></textarea>
      </div>
      <div class="field wide">
        <label>FEN</label>
        <input type="text" class="mono js-fen">
      </div>
      <div class="field">
        <label>Moves (UCI or SAN, space-separated)</label>
        <input type="text" class="mono js-moves" placeholder="e.g. b5c7 or Nc7+">
      </div>
      <div class="field">
        <label>Orientation</label>
        <select class="js-orientation">
          <option value="w">White at bottom</option>
          <option value="b">Black at bottom</option>
        </select>
      </div>
      <div class="field wide">
        <label>Caption (shown beneath diagram)</label>
        <input type="text" class="js-caption">
      </div>
      <div class="field">
        <label>Arrows (from-&gt;to:kind)</label>
        <input type="text" class="mono js-arrows" placeholder="b5->c7:success, c7->e8:danger">
      </div>
      <div class="field">
        <label>Markers (sq:kind)</label>
        <input type="text" class="mono js-markers" placeholder="e8:frameDanger">
      </div>
      <div class="btn-row wide">
        <button class="btn primary js-save" type="button">Save concept</button>
        <button class="btn danger ghost js-delete" type="button">Delete</button>
        <span class="small muted js-feedback"></span>
      </div>
    </div>
  `;

  const titleEl = card.querySelector(".js-title");
  const statusEl = card.querySelector(".js-status");
  const summaryEl = card.querySelector(".js-summary");
  const bulletsEl = card.querySelector(".js-bullets");
  const fenEl = card.querySelector(".js-fen");
  const movesEl = card.querySelector(".js-moves");
  const orientEl = card.querySelector(".js-orientation");
  const captionEl = card.querySelector(".js-caption");
  const arrowsEl = card.querySelector(".js-arrows");
  const markersEl = card.querySelector(".js-markers");
  const lichessEl = card.querySelector(".js-lichess-edit");
  const stepLabelEl = card.querySelector(".js-step-label");
  const fbEl = card.querySelector(".js-feedback");

  let conceptId = concept.id || "";
  titleEl.value = concept.title || "";
  statusEl.value = concept.status === "approved" ? "approved" : "draft";
  summaryEl.value = concept.summary || "";
  bulletsEl.value = (concept.bullets || []).join("\n");
  fenEl.value = concept.fen || "4k3/8/8/8/8/8/8/4K3 w - - 0 1";
  movesEl.value = (concept.moves || []).join(" ");
  orientEl.value = concept.orientation === "b" ? "b" : "w";
  captionEl.value = concept.caption || "";
  arrowsEl.value = formatArrows(concept.arrows || []);
  markersEl.value = formatMarkers(concept.markers || []);

  const board = createBoard(card.querySelector(".js-board"), {
    position: fenEl.value,
    orientation: orientEl.value,
    settings,
    annotator: true,
    force2d: true,
  });

  let frames = [];
  let step = 0;

  function drawFromFields() {
    drawAnnotations(board, parseArrows(arrowsEl.value), parseMarkers(markersEl.value));
  }

  function rebuildPreview() {
    const fen = fenEl.value.trim();
    if (lichessEl) lichessEl.href = `https://lichess.org/editor/${fen.replace(/ /g, "_")}`;
    board.setOrientation(orientEl.value, false);
    try {
      frames = buildStepFrames(fen, movesEl.value);
      step = 0;
      board.setPosition(frames[0].fen, false);
      drawFromFields();
      stepLabelEl.textContent = "Start";
    } catch {
      frames = [];
      stepLabelEl.textContent = "Invalid FEN";
    }
  }

  async function showStep(nextStep) {
    if (!frames.length) return;
    step = Math.max(0, Math.min(nextStep, frames.length - 1));
    await board.setPosition(frames[step].fen, true);
    if (step === 0) drawFromFields();
    else clearAnnotations(board);
    stepLabelEl.textContent =
      step === 0 ? "Start" : `${step}/${frames.length - 1} · ${frames[step].label}`;
  }

  card.querySelectorAll(".js-nav").forEach((btn) => {
    btn.addEventListener("click", () => {
      const nav = btn.dataset.nav;
      if (nav === "first") showStep(0);
      else if (nav === "prev") showStep(step - 1);
      else if (nav === "next") showStep(step + 1);
      else if (nav === "last") showStep(frames.length - 1);
    });
  });

  [fenEl, movesEl, orientEl, arrowsEl, markersEl].forEach((input) => {
    input.addEventListener("change", rebuildPreview);
  });

  card.querySelector(".js-sync-ann").addEventListener("click", () => {
    const drawnArrows = (board.getArrows?.() || []).map((a) => ({
      from: a.from,
      to: a.to,
      kind: (a.type?.class || "").replace("arrow-", "") || "success",
    }));
    const drawnMarkers = (board.getMarkers?.() || []).map((m) => ({
      sq: m.square,
      kind: "frameDanger",
    }));
    arrowsEl.value = formatArrows(drawnArrows);
    markersEl.value = formatMarkers(drawnMarkers);
    window.toast("Synced drawn annotations");
  });

  card.querySelector(".js-save").addEventListener("click", async () => {
    fbEl.textContent = "Saving…";
    try {
      const res = await fetch(`/api/admin/phase1/${encodeURIComponent(data.track)}/concept`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          id: conceptId,
          title: titleEl.value,
          status: statusEl.value,
          summary: summaryEl.value,
          bullets: bulletsEl.value.split("\n"),
          fen: fenEl.value,
          moves: movesEl.value,
          orientation: orientEl.value,
          caption: captionEl.value,
          arrows: parseArrows(arrowsEl.value),
          markers: parseMarkers(markersEl.value),
        }),
      });
      const out = await res.json();
      if (!res.ok) throw new Error(out.detail || "Save failed");
      conceptId = out.concept.id;
      fenEl.value = out.concept.fen;
      movesEl.value = (out.concept.moves || []).join(" ");
      rebuildPreview();
      fbEl.textContent = "Saved";
      window.toast("Concept saved");
    } catch (err) {
      fbEl.textContent = err.message || "Error";
      window.toast(err.message || "Save failed", true);
    }
  });

  card.querySelector(".js-delete").addEventListener("click", async () => {
    if (!confirm("Delete this concept diagram?")) return;
    if (conceptId) {
      const res = await fetch(`/api/admin/phase1/${encodeURIComponent(data.track)}/concept/delete`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ id: conceptId }),
      });
      if (!res.ok) {
        window.toast("Delete failed", true);
        return;
      }
    }
    card.remove();
    updateCount();
    window.toast("Concept deleted");
  });

  rebuildPreview();
  return card;
}

data.concepts.forEach((c) => listEl.append(createConceptCard(c)));
updateCount();

document.getElementById("add-concept-btn")?.addEventListener("click", () => {
  const card = createConceptCard({
    id: "",
    title: "New pattern",
    status: "draft",
    summary: "",
    bullets: [],
    fen: "4k3/8/8/8/8/8/8/4K3 w - - 0 1",
    moves: [],
    orientation: "w",
    caption: "",
    arrows: [],
    markers: [],
  });
  listEl.append(card);
  updateCount();
  card.scrollIntoView({ behavior: "smooth", block: "center" });
});

document.getElementById("theory-form")?.addEventListener("submit", async (e) => {
  e.preventDefault();
  const res = await fetch(`/api/admin/phase1/${encodeURIComponent(data.track)}/theory`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      title: document.getElementById("th-title").value,
      tagline: document.getElementById("th-tagline").value,
      basic_theory: document.getElementById("th-basic").value,
      checklist: document.getElementById("th-checklist").value.split("\n"),
    }),
  });
  if (res.ok) window.toast("Theory saved");
  else window.toast("Could not save theory", true);
});
