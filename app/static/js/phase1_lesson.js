import { INPUT_EVENT_TYPE } from "../vendor/cm-chessboard/src/Chessboard.js";
import { Chess } from "../vendor/chess.js";
import { readSettings } from "./settings.js";
import { apiJson, clientPhase1CompletedIds, isStaticMode } from "./backend.js";
import {
  ARROW_TYPE,
  MARKER_TYPE,
  buildStepFrames,
  clearAnnotations,
  clearLegalMoveHints,
  createBoard,
  drawAnnotations,
  showLegalMoveHints,
  showPromotionDialog,
  tryProbeMove,
} from "./board_utils.js";

const dataEl = document.getElementById("phase1-chapter-data");
const chapter = JSON.parse(dataEl.textContent);
const settings = readSettings();
const completedSet = new Set(
  chapter.examples.filter((e) => e.completed).map((e) => e.id),
);
if (isStaticMode()) {
  for (const id of clientPhase1CompletedIds(chapter.track)) {
    completedSet.add(id);
  }
}

function updateChapterBadge() {
  const badge = document.getElementById("chapter-progress-badge");
  if (badge) {
    badge.textContent = `${completedSet.size} / ${chapter.examples.length} examples`;
  }
}

// 1. Concept diagrams (annotated step-through boards)
function initConcept(concept, idx) {
  const host = document.getElementById(`concept-board-${idx}`);
  const label = document.getElementById(`concept-step-label-${idx}`);
  if (!host) return;

  const frames = buildStepFrames(concept.fen, concept.moves || []);
  const board = createBoard(host, {
    position: frames[0].fen,
    orientation: concept.orientation || "w",
    settings,
    force2d: true,
  });

  let step = 0;
  async function showStep(nextStep) {
    step = Math.max(0, Math.min(nextStep, frames.length - 1));
    await board.setPosition(frames[step].fen, true);
    if (step === 0) drawAnnotations(board, concept.arrows, concept.markers);
    else clearAnnotations(board);
    if (label) {
      label.textContent =
        step === 0 ? "Start" : `${step}/${frames.length - 1} · ${frames[step].label}`;
    }
  }

  drawAnnotations(board, concept.arrows, concept.markers);

  document.querySelectorAll(`[data-concept-nav^="${idx}:"]`).forEach((btn) => {
    btn.addEventListener("click", () => {
      const action = btn.dataset.conceptNav.split(":")[1];
      if (action === "first") showStep(0);
      else if (action === "prev") showStep(step - 1);
      else if (action === "next") showStep(step + 1);
      else if (action === "last") showStep(frames.length - 1);
    });
  });
}

// 2. Interactive 5 worked examples (movable, unrated)
function initExample(ex, idx) {
  const host = document.getElementById(`ex-board-${idx}`);
  const fb = document.getElementById(`ex-feedback-${idx}`);
  const statusEl = document.getElementById(`ex-status-${idx}`);
  const explainBox = document.getElementById(`ex-explain-box-${idx}`);
  const explainText = document.getElementById(`ex-explain-text-${idx}`);
  const promoEl = document.getElementById(`ex-promo-${idx}`);
  const hintBtn = document.getElementById(`ex-hint-${idx}`);
  const solBtn = document.getElementById(`ex-sol-${idx}`);
  const resetBtn = document.getElementById(`ex-reset-${idx}`);
  const cardEl = document.getElementById(`example-${idx}`);
  if (!host) return;

  const board = createBoard(host, {
    position: ex.start_fen,
    orientation: ex.orientation,
    settings,
    annotator: true,
    markers: true,
    force2d: true,
  });

  let game = new Chess(ex.start_fen);
  let ply = 0;
  let solved = false;
  let locked = false;
  let hintLevel = 0;
  let pendingPromo = null;

  function setFb(kind, text) {
    fb.className = `feedback ${kind}`;
    fb.textContent = text;
  }

  function markCompleted(arrows, markers, explanation) {
    completedSet.add(ex.id);
    updateChapterBadge();
    cardEl?.classList.add("is-done");
    if (statusEl) {
      statusEl.className = "badge green";
      statusEl.textContent = "Completed";
    }
    const toc = document.getElementById(`toc-ex-${ex.id}`);
    if (toc) toc.classList.add("done-pill");
    drawAnnotations(board, arrows || [], markers || []);
    if (explanation && explainBox && explainText) {
      explainText.textContent = explanation;
      explainBox.classList.remove("hidden");
    }
  }

  async function submitMove(from, to, promotion) {
    if (locked || solved) return;
    locked = true;
    clearLegalMoveHints(board);
    board.disableMoveInput();
    const preFen = game.fen();
    const uci = `${from}${to}${promotion || ""}`;
    try {
      const data = await apiJson("/api/phase1/attempt", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ example_id: ex.id, uci, ply }),
      });
      const v = data.validation;
      if (!v.correct) {
        await board.setPosition(preFen, false);
        setFb("bad", v.legal ? "Not the winning tactic — try again." : "Illegal move.");
        locked = false;
        board.enableMoveInput(handleInput, ex.orientation);
        return;
      }

      clearAnnotations(board);
      await board.setPosition(v.fen_after, false);

      if (v.solved) {
        ply = v.next_ply;
        solved = true;
        setFb("ok", "Correct! Notice the highlighted tactical pattern.");
        markCompleted(data.arrows, data.markers, data.explanation);
        return;
      }

      if (v.reply) {
        setFb("info", `${v.san} — correct. Opponent replies…`);
        await new Promise((r) => setTimeout(r, 220));
        await board.setPosition(v.reply.fen, settings.animation > 0);
        game = new Chess(v.reply.fen);
        ply = v.next_ply;
        setFb("info", "Continue the tactic — your move.");
      } else {
        ply = v.next_ply;
      }
      locked = false;
      board.enableMoveInput(handleInput, ex.orientation);
    } catch (err) {
      await board.setPosition(preFen, false);
      setFb("bad", err.message || "Could not verify move");
      locked = false;
      board.enableMoveInput(handleInput, ex.orientation);
    }
  }

  function handleInput(event) {
    if (event.type === INPUT_EVENT_TYPE.moveInputStarted) {
      showLegalMoveHints(board, game, event.squareFrom);
      return true;
    }
    if (
      event.type === INPUT_EVENT_TYPE.moveInputFinished ||
      event.type === INPUT_EVENT_TYPE.moveInputCanceled
    ) {
      clearLegalMoveHints(board);
      return false;
    }
    if (event.type !== INPUT_EVENT_TYPE.validateMoveInput) return false;
    clearLegalMoveHints(board);
    if (locked || solved) return false;

    const { squareFrom: from, squareTo: to } = event;
    const probe = tryProbeMove(game, from, to);
    if (!probe) return false;

    if (probe.isPromotion) {
      pendingPromo = { from, to };
      showPromotionDialog(promoEl, ex.orientation);
      return false;
    }
    submitMove(from, to, null);
    return true;
  }

  promoEl?.querySelectorAll("[data-promo]").forEach((btn) => {
    btn.addEventListener("click", () => {
      if (!pendingPromo) return;
      const { from, to } = pendingPromo;
      pendingPromo = null;
      promoEl.classList.add("hidden");
      submitMove(from, to, btn.dataset.promo);
    });
  });

  hintBtn?.addEventListener("click", async () => {
    if (locked || solved) return;
    let h;
    try {
      h = await apiJson(
        `/api/phase1/hint?example_id=${encodeURIComponent(ex.id)}&ply=${ply}`,
      );
    } catch {
      return;
    }
    hintLevel += 1;
    clearAnnotations(board);
    if (hintLevel === 1 && (h.markers || []).length) {
      for (const m of h.markers) {
        board.addMarker?.(MARKER_TYPE[m.kind] || MARKER_TYPE.framePrimary, m.sq);
      }
      setFb("warn", "Pattern hint: look at the highlighted piece and target squares. Click again for move arrow.");
    } else {
      board.addArrow?.(ARROW_TYPE.info, h.from, h.to);
      setFb("warn", `Move hint: ${h.from} → ${h.to}`);
    }
  });

  solBtn?.addEventListener("click", async () => {
    if (locked || solved) return;
    locked = true;
    clearLegalMoveHints(board);
    board.disableMoveInput();
    let data;
    try {
      data = await apiJson(
        `/api/phase1/solution?example_id=${encodeURIComponent(ex.id)}&ply=${ply}`,
      );
    } catch {
      locked = false;
      board.enableMoveInput(handleInput, ex.orientation);
      return;
    }
    for (const step of data.moves) {
      await new Promise((r) => setTimeout(r, 340));
      await board.setPosition(step.fen, true);
    }
    solved = true;
    setFb("warn", "Solution shown. Study the pattern arrows and reset to retry anytime.");
    markCompleted(data.arrows, data.markers, data.explanation);
  });

  resetBtn?.addEventListener("click", async () => {
    game = new Chess(ex.start_fen);
    ply = 0;
    solved = false;
    locked = false;
    hintLevel = 0;
    pendingPromo = null;
    promoEl?.classList.add("hidden");
    explainBox?.classList.add("hidden");
    clearLegalMoveHints(board);
    clearAnnotations(board);
    await board.setPosition(ex.start_fen, false);
    board.enableMoveInput(handleInput, ex.orientation);
    setFb("info", "Play the winning move on the board.");
  });

  board.enableMoveInput(handleInput, ex.orientation);
  if (completedSet.has(ex.id)) {
    cardEl?.classList.add("is-done");
    if (statusEl) {
      statusEl.className = "badge green";
      statusEl.textContent = "Completed";
    }
    const toc = document.getElementById(`toc-ex-${ex.id}`);
    if (toc) toc.classList.add("done-pill");
  }
}

updateChapterBadge();
chapter.concepts.forEach(initConcept);
chapter.examples.forEach(initExample);
