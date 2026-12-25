import { FEN } from "../../vendor/cm-chessboard/src/Chessboard.js";
import { createBoard, MARKER_TYPE, showPromotionDialog } from "../board_utils.js";

// Own the board and its listeners for exactly one session. The host controls
// navigation, feedback and how (or whether) results are recorded.
export function mountVisualizeBoard({ host, promotionDialog, session, settings, onAttempt, onFrame, onStart, onInteract }) {
  const board = createBoard(host, {
    position: session.displayFen ?? FEN.empty,
    orientation: session.side,
    settings,
  });
  let source, promotion, timer;

  function clearInput() {
    source = promotion = null;
    promotionDialog.classList.add("hidden");
    board.removeMarkers();
  }

  function render(animated = false) {
    clearInput();
    board.setPosition(session.displayFen ?? FEN.empty, animated);
  }

  function submit(move) {
    clearInput();
    const result = session.attempt(move);
    if (result.status === "continue" && !session.remaining) render(true);
    onAttempt(result);
  }

  function selectSquare({ square }) {
    if (!square || session.phase === "review" || promotion) return;
    onInteract?.();
    if (session.phase === "study") {
      session.start();
      if (session.remaining && session.mode === "blind") {
        board.setPosition(FEN.empty, false);
      }
      onStart?.();
    }
    if (!source) {
      source = square;
      board.addMarker(MARKER_TYPE.framePrimary, source);
      return;
    }
    if (square === source) return clearInput();
    const move = { from: source, to: square };
    if (session.needsPromotion(move)) {
      promotion = move;
      showPromotionDialog(promotionDialog, session.side);
    } else {
      submit(move);
    }
  }

  function promote(event) {
    const piece = event.target.closest("[data-promo]")?.dataset.promo;
    if (piece && promotion) submit({ ...promotion, promotion: piece });
  }

  function step(index, autoplay = false) {
    clearTimeout(timer);
    const frame = session.review[index];
    board.setPosition(frame.fen, autoplay && index > 0);
    onFrame(index, frame);
    if (autoplay && index + 1 < session.review.length) {
      timer = setTimeout(() => step(index + 1, true), 780);
    }
  }

  board.enableSquareSelect("click", selectSquare);
  promotionDialog.addEventListener("click", promote);
  return {
    render, clearInput, step,
    replay() {
      clearInput();
      if (settings.animation) step(0, true);
      else step(session.review.length - 1);
    },
    flip() {
      board.setOrientation(board.getOrientation() === "w" ? "b" : "w");
    },
    destroy() {
      clearTimeout(timer);
      clearInput();
      promotionDialog.removeEventListener("click", promote);
      board.disableSquareSelect("click");
      board.destroy();
    },
  };
}
