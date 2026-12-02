import {
  BORDER_TYPE,
  Chessboard,
} from "../vendor/cm-chessboard/src/Chessboard.js";
import {
  ARROW_TYPE,
  Arrows,
} from "../vendor/cm-chessboard/src/extensions/arrows/Arrows.js";
import {
  MARKER_TYPE,
  Markers,
} from "../vendor/cm-chessboard/src/extensions/markers/Markers.js";
import { RightClickAnnotator } from "../vendor/cm-chessboard/src/extensions/right-click-annotator/RightClickAnnotator.js";
import { Chess } from "../vendor/chess.js";

export { ARROW_TYPE, MARKER_TYPE };

const ASSETS_URL = new URL("../vendor/cm-chessboard/assets/", import.meta.url).href;

export function createBoard(
  host,
  { position, orientation = "w", settings, annotator = false, markers = true },
) {
  const extensions = [{ class: Arrows, props: {} }];
  if (markers) extensions.push({ class: Markers, props: { autoMarkers: null } });
  if (annotator) extensions.push({ class: RightClickAnnotator, props: {} });

  return new Chessboard(host, {
    position,
    orientation,
    responsive: true,
    assetsUrl: ASSETS_URL,
    style: {
      cssClass: settings.theme,
      showCoordinates: settings.coords,
      borderType: BORDER_TYPE.none,
      animationDuration: settings.animation,
      pieces: { file: settings.pieces },
    },
    extensions,
  });
}

export function clearAnnotations(board) {
  if (!board) return;
  if (board.setAnnotations) board.setAnnotations({ arrows: [], markers: [] });
  else {
    board.removeArrows?.();
    board.removeMarkers?.();
  }
}

export function drawAnnotations(board, arrows = [], markers = []) {
  clearAnnotations(board);
  for (const a of arrows || []) {
    board.addArrow?.(ARROW_TYPE[a.kind] || ARROW_TYPE.success, a.from, a.to);
  }
  for (const m of markers || []) {
    board.addMarker?.(MARKER_TYPE[m.kind] || MARKER_TYPE.framePrimary, m.sq);
  }
}

export function clearLegalMoveHints(board) {
  if (!board) return;
  board.removeMarkers?.(MARKER_TYPE.square);
  board.removeLegalMovesMarkers?.();
}

export function showLegalMoveHints(board, game, from) {
  if (!board || !game || !from) return;
  try {
    clearLegalMoveHints(board);
    board.addMarker?.(MARKER_TYPE.square, from);
    board.addLegalMovesMarkers?.(game.moves({ square: from, verbose: true }));
  } catch {
    /* ignore unsupported positions */
  }
}

export function tryProbeMove(game, from, to) {
  if (!game || !from || !to) return null;
  try {
    const probe = game.move({ from, to, promotion: "q" });
    if (!probe) return null;
    game.undo();
    return { isPromotion: probe.flags.includes("p") };
  } catch {
    return null;
  }
}

export function buildStepFrames(fen, moves = []) {
  const g = new Chess(fen);
  const frames = [{ fen: g.fen(), label: "Start" }];
  const tokens = Array.isArray(moves)
    ? moves
    : String(moves || "").trim().split(/[\s,]+/).filter(Boolean);
  for (const tok of tokens) {
    let mv = null;
    if (/^[a-h][1-8][a-h][1-8][qrbn]?$/i.test(tok)) {
      mv = g.move({
        from: tok.slice(0, 2).toLowerCase(),
        to: tok.slice(2, 4).toLowerCase(),
        promotion: tok[4]?.toLowerCase(),
      });
    } else {
      mv = g.move(tok);
    }
    if (!mv) break;
    frames.push({ fen: g.fen(), label: mv.san });
  }
  return frames;
}

export function showPromotionDialog(promoEl, orientation) {
  if (!promoEl) return;
  const glyphs =
    orientation === "w"
      ? { q: "♕", r: "♖", b: "♗", n: "♘" }
      : { q: "♛", r: "♜", b: "♝", n: "♞" };
  for (const btn of promoEl.querySelectorAll("[data-promo]")) {
    btn.textContent = glyphs[btn.dataset.promo];
  }
  promoEl.classList.remove("hidden");
}
