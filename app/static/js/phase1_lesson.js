import { Chess } from "../vendor/chess.js";
import { readSettings } from "./settings.js";
import {
  clientPhase1CompletedIds,
  completePhase1Example,
  isStaticMode,
  loadPhase1Chapters,
} from "./backend.js";
import { puzzleHint, puzzleSolution, validateMove } from "./engine.js";
import {
  ARROW_TYPE,
  MARKER_TYPE,
  buildStepFrames,
  clearAnnotations,
  clearLegalMoveHints,
  createBoard,
  drawAnnotations,
  bindChessInput,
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
  if (!host) return;
  const cardEl = host.closest(".example-card");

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

  function setFb(kind, text) {
    fb.className = `feedback ${kind}`;
    fb.textContent = text;
  }

  function showCompleted() {
    cardEl?.classList.add("is-done");
    if (statusEl) {
      statusEl.className = "badge green";
      statusEl.textContent = "Completed";
    }
    const toc = document.getElementById(`toc-ex-${ex.id}`);
    if (toc) toc.classList.add("done-pill");
  }

  function markCompleted(arrows, markers, explanation) {
    completedSet.add(ex.id);
    updateChapterBadge();
    showCompleted();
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
      const chapters = await loadPhase1Chapters();
      const fullEx = chapters[chapter.track]?.examples?.find((e) => e.id === ex.id);
      if (!fullEx) throw new Error("unknown Phase 1 example");
      const v = validateMove(fullEx, uci, ply);
      if (!v.correct) {
        await board.setPosition(preFen, false);
        setFb("bad", v.legal ? "Not the winning tactic — try again." : "Illegal move.");
        locked = false;
        chessInput.enable();
        return;
      }

      clearAnnotations(board);
      await board.setPosition(v.fen_after, false);

      if (v.solved) {
        ply = v.next_ply;
        solved = true;
        await completePhase1Example(chapter.track, ex.id);
        setFb("ok", "Correct! Notice the highlighted tactical pattern.");
        markCompleted(fullEx.arrows || [], fullEx.markers || [], fullEx.explanation || "");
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
      chessInput.enable();
    } catch (err) {
      await board.setPosition(preFen, false);
      setFb("bad", err.message || "Could not verify move");
      locked = false;
      chessInput.enable();
    }
  }

  const chessInput = bindChessInput({
    getBoard: () => board,
    getGame: () => game,
    canMove: () => !locked && !solved,
    orientation: () => ex.orientation,
    promoEl,
    submitMove,
  });

  hintBtn?.addEventListener("click", async () => {
    if (locked || solved) return;
    let h;
    try {
      const chapters = await loadPhase1Chapters();
      const fullEx = chapters[chapter.track]?.examples?.find((e) => e.id === ex.id);
      if (!fullEx) return;
      h = { ...puzzleHint(fullEx, ply), markers: fullEx.markers || [] };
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
    let fullEx;
    let moves;
    try {
      const chapters = await loadPhase1Chapters();
      fullEx = chapters[chapter.track]?.examples?.find((e) => e.id === ex.id);
      if (!fullEx) throw new Error("unknown Phase 1 example");
      moves = puzzleSolution(fullEx, ply);
      await completePhase1Example(chapter.track, ex.id);
    } catch {
      locked = false;
      chessInput.enable();
      return;
    }
    for (const step of moves) {
      await new Promise((r) => setTimeout(r, 340));
      await board.setPosition(step.fen, true);
    }
    solved = true;
    setFb("warn", "Solution shown. Study the pattern arrows and reset to retry anytime.");
    markCompleted(fullEx.arrows || [], fullEx.markers || [], fullEx.explanation || "");
  });

  resetBtn?.addEventListener("click", async () => {
    game = new Chess(ex.start_fen);
    ply = 0;
    solved = false;
    locked = false;
    hintLevel = 0;
    chessInput.cancelPromotion();
    explainBox?.classList.add("hidden");
    clearLegalMoveHints(board);
    clearAnnotations(board);
    await board.setPosition(ex.start_fen, false);
    chessInput.enable();
    setFb("info", "Play the winning move on the board.");
  });

  chessInput.enable();
  if (completedSet.has(ex.id)) showCompleted();
}

updateChapterBadge();
chapter.concepts.forEach(initConcept);
chapter.examples.forEach(initExample);
