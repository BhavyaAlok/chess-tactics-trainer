import {
  BORDER_TYPE,
  INPUT_EVENT_TYPE,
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

let board3dModPromise = null;
function loadBoard3D() {
  if (!board3dModPromise) board3dModPromise = import("./board3d.js");
  return board3dModPromise;
}

class Board3DProxy {
  constructor(host, options) {
    this.host = host;
    this.options = options;
    this.instance = null;
    this.destroyed = false;
    this._orientation = options.orientation === "b" ? "b" : "w";
    this._fen = options.position;
    this._arrows = [];
    this._markers = [];
    this._legalDots = [];
    this._selectHandler = null;
    this._hoverHandler = null;
    this._moveInput = null;

    host.closest(".board-shell")?.classList.add("is-3d");

    loadBoard3D()
      .then(({ createBoard3D }) => {
        if (this.destroyed) return;
        this._attach(
          createBoard3D(host, {
            ...options,
            position: this._fen,
            orientation: this._orientation,
          }),
        );
      })
      .catch((err) => {
        console.error("Falling back to 2D board:", err);
        if (this.destroyed) return;
        host.closest(".board-shell")?.classList.remove("is-3d");
        this._attach(create2DBoard(host, { ...options, position: this._fen, orientation: this._orientation }));
      });
  }

  _attach(inst) {
    this.instance = inst;
    inst.setOrientation(this._orientation);
    if (this._fen !== undefined) inst.setPosition(this._fen, false);
    if (this._arrows.length || this._markers.length) {
      inst.setAnnotations?.({ arrows: this._arrows, markers: this._markers });
    }
    if (this._legalDots.length) inst.addLegalMovesMarkers?.(this._legalDots);
    if (this._selectHandler) inst.enableSquareSelect?.("click", this._selectHandler);
    if (this._hoverHandler) inst.setHoverHandler?.(this._hoverHandler);
    if (this._moveInput) inst.enableMoveInput?.(this._moveInput.handler, this._moveInput.color);
  }

  setPosition(fen, animated = false) {
    this._fen = fen;
    return this.instance ? this.instance.setPosition(fen, animated) : Promise.resolve();
  }
  setOrientation(side, animated = false) {
    this._orientation = side === "b" ? "b" : "w";
    this.instance?.setOrientation(this._orientation, animated);
  }
  getOrientation() {
    return this.instance ? this.instance.getOrientation() : this._orientation;
  }
  addMarker(type, square) {
    this._markers.push({ type, square });
    this.instance?.addMarker?.(type, square);
  }
  removeMarkers(type) {
    this._markers = type ? this._markers.filter((m) => m.type !== type) : [];
    this.instance?.removeMarkers?.(type);
  }
  addArrow(type, from, to) {
    this._arrows.push({ type, from, to });
    this.instance?.addArrow?.(type, from, to);
  }
  removeArrows(type) {
    this._arrows = type ? this._arrows.filter((a) => a.type !== type) : [];
    this.instance?.removeArrows?.(type);
  }
  setAnnotations({ arrows = [], markers = [] } = {}) {
    this._arrows = [...arrows];
    this._markers = [...markers];
    this.instance?.setAnnotations?.({ arrows, markers });
  }
  addLegalMovesMarkers(moves) {
    this._legalDots = [...(moves || [])];
    this.instance?.addLegalMovesMarkers?.(moves);
  }
  removeLegalMovesMarkers() {
    this._legalDots = [];
    this.instance?.removeLegalMovesMarkers?.();
  }
  setPreviewArrow(from, to, kind = "yellow") {
    this.instance?.setPreviewArrow?.(from, to, kind);
  }
  setHoverHandler(handler) {
    this._hoverHandler = handler || null;
    this.instance?.setHoverHandler?.(this._hoverHandler);
  }
  enableSquareSelect(event, handler) {
    this._selectHandler = handler;
    this.instance?.enableSquareSelect?.(event, handler);
  }
  disableSquareSelect() {
    this._selectHandler = null;
    this.instance?.disableSquareSelect?.();
  }
  enableMoveInput(handler, color) {
    this._moveInput = { handler, color };
    this.instance?.enableMoveInput?.(handler, color);
  }
  disableMoveInput() {
    this._moveInput = null;
    this.instance?.disableMoveInput?.();
  }
  destroy() {
    this.destroyed = true;
    this.host.closest(".board-shell")?.classList.remove("is-3d");
    this.instance?.destroy?.();
    this.instance = null;
  }
}

function create2DBoard(
  host,
  { position, orientation = "w", settings, annotator = false, markers = true },
) {
  const extensions = [{ class: Arrows, props: {} }];
  if (markers) extensions.push({ class: Markers, props: { autoMarkers: null } });
  if (annotator) extensions.push({ class: RightClickAnnotator, props: {} });

  host.closest(".board-shell")?.classList.remove("is-3d");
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

export function createBoard(host, options) {
  if (options?.settings?.board3d && !options?.force2d) {
    return new Board3DProxy(host, options);
  }
  return create2DBoard(host, options);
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

function showLegalMoveHints(board, game, from) {
  if (!board || !game || !from) return;
  try {
    clearLegalMoveHints(board);
    board.addMarker?.(MARKER_TYPE.square, from);
    board.addLegalMovesMarkers?.(game.moves({ square: from, verbose: true }));
  } catch {
    /* ignore unsupported positions */
  }
}

function tryProbeMove(game, from, to) {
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

// Board and game can be replaced between puzzles or after changing board settings.
export function bindChessInput({ getBoard, getGame, canMove, orientation, promoEl, submitMove }) {
  let pending = null;

  function cancelPromotion() {
    pending = null;
    promoEl?.classList.add("hidden");
  }

  promoEl?.querySelectorAll("[data-promo]").forEach((btn) => {
    btn.addEventListener("click", () => {
      if (!pending) return;
      const { from, to } = pending;
      cancelPromotion();
      submitMove(from, to, btn.dataset.promo);
    });
  });

  function handleInput({ type, squareFrom: from, squareTo: to }) {
    if (type === INPUT_EVENT_TYPE.moveInputStarted) {
      showLegalMoveHints(getBoard(), getGame(), from);
      return true;
    }
    if (type === INPUT_EVENT_TYPE.moveInputFinished || type === INPUT_EVENT_TYPE.moveInputCanceled) {
      clearLegalMoveHints(getBoard());
      return false;
    }
    if (type !== INPUT_EVENT_TYPE.validateMoveInput) return false;
    clearLegalMoveHints(getBoard());
    if (!canMove()) return false;
    const probe = tryProbeMove(getGame(), from, to);
    if (!probe) return false;
    if (probe.isPromotion) {
      pending = { from, to };
      showPromotionDialog(promoEl, orientation());
      return false;
    }
    submitMove(from, to, null);
    return true;
  }

  return {
    enable: () => getBoard().enableMoveInput(handleInput, orientation()),
    cancelPromotion,
  };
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
