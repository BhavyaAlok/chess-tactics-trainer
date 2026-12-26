import { createBoard, MARKER_TYPE } from "./board_utils.js";
import { readSettings } from "./settings.js";

const FROZEN_FEN = "8/5pkp/6p1/1p3PP1/1p2P3/2r5/r7/2R3K1 w - - 1 40";
const REAL_START = "8/5pkp/6p1/1p3PP1/1p2P3/2r5/2r5/3R2K1 w - - 3 41";
const AFTER_F6 = "8/5pkp/5Pp1/1p4P1/1p2P3/2r5/2r5/3R2K1 b - - 0 41";
const AFTER_KH8 = "7k/5p1p/5Pp1/1p4P1/1p2P3/2r5/2r5/3R2K1 w - - 1 42";
const MATE_FEN = "3R3k/5p1p/5Pp1/1p4P1/1p2P3/2r5/2r5/6K1 b - - 2 42";

const HISTORY = "40. Rd1  40… Rac2";

function squarePercent(sq) {
  const file = sq.charCodeAt(0) - 97;
  const rank = Number(sq[1]) - 1;
  return { left: (file + 0.5) * 12.5, top: (7 - rank + 0.5) * 12.5 };
}

export function mountVisualizeDemo(container) {
  if (!container) return null;
  container.innerHTML = `
    <div class="vdemo">
      <div class="vdemo-boards">
        <div class="vdemo-pane">
          <div class="vdemo-pane-label">Actual position <span>(live)</span></div>
          <div class="board-shell vdemo-shell">
            <div class="vdemo-board vdemo-actual"></div>
          </div>
        </div>
        <div class="vdemo-pane">
          <div class="vdemo-pane-label">What you see <span>(click here · frozen)</span></div>
          <div class="board-shell vdemo-shell vdemo-shell-play">
            <div class="vdemo-board vdemo-frozen"></div>
            <div class="vdemo-tap" aria-hidden="true" hidden><span></span></div>
          </div>
        </div>
      </div>

      <div class="vdemo-info">
        <div class="vdemo-notes">
          <div class="puzzle-note before">
            <span class="note-label">Game history (2 plies)</span>
            <strong class="mono">${HISTORY}</strong>
          </div>
          <div class="puzzle-note after">
            <span class="note-label">Moves played</span>
            <strong class="mono vdemo-played">—</strong>
          </div>
        </div>
        <div class="feedback info vdemo-caption" role="status"></div>
      </div>

      <div class="vdemo-footer">
        <div class="vdemo-controls">
          <button class="btn sm" type="button" data-demo="hint">Hint</button>
          <button class="btn sm" type="button" data-demo="show">Do step for me</button>
          <button class="btn sm" type="button" data-demo="restart">Restart</button>
        </div>
        <div class="vdemo-meta">
          <span class="badge blue vdemo-step">Step 1 / 2</span>
        </div>
      </div>
    </div>
  `;

  const actualEl = container.querySelector(".vdemo-actual");
  const frozenEl = container.querySelector(".vdemo-frozen");
  const tapEl = container.querySelector(".vdemo-tap");
  const stepEl = container.querySelector(".vdemo-step");
  const playedEl = container.querySelector(".vdemo-played");
  const captionEl = container.querySelector(".vdemo-caption");
  const hintBtn = container.querySelector('[data-demo="hint"]');
  const showBtn = container.querySelector('[data-demo="show"]');

  let actualBoard = null;
  let frozenBoard = null;
  let stage = 0; // 0: play f5->f6, 1: animating reply, 2: play d1->d8, 3: solved
  let source = null;
  let replyTimer = null;

  function setCaption(kind, text) {
    captionEl.className = "feedback vdemo-caption " + kind;
    captionEl.textContent = text;
  }

  function showTap(sq) {
    if (!sq) {
      tapEl.hidden = true;
      return;
    }
    const pos = squarePercent(sq);
    tapEl.style.left = `${pos.left}%`;
    tapEl.style.top = `${pos.top}%`;
    tapEl.hidden = false;
    tapEl.classList.remove("is-pulse");
    void tapEl.offsetWidth;
    tapEl.classList.add("is-pulse");
  }

  function syncUI() {
    if (stage === 0) {
      stepEl.className = "badge blue vdemo-step";
      stepEl.textContent = "Step 1 / 2";
      playedEl.textContent = "—";
      hintBtn.disabled = showBtn.disabled = false;
      showTap("f5");
      actualBoard.addMarker(MARKER_TYPE.framePrimary, "f5");
      setCaption("info", "Read 40. Rd1  40… Rac2. On the right (frozen) board, click the glowing f5 square first!");
    } else if (stage === 1) {
      stepEl.className = "badge blue vdemo-step";
      stepEl.textContent = "Black replies…";
      playedEl.textContent = "41. f6+";
      hintBtn.disabled = showBtn.disabled = true;
      setCaption("ok", "Good! Playing 41. f6+ on the left (actual) board — watch Black reply.");
    } else if (stage === 2) {
      stepEl.className = "badge blue vdemo-step";
      stepEl.textContent = "Step 2 / 2";
      playedEl.textContent = "41. f6+ Kh8";
      hintBtn.disabled = showBtn.disabled = false;
      showTap("d1");
      actualBoard.addMarker(MARKER_TYPE.framePrimary, "d1");
      setCaption("info", "Black replied 41… Kh8 on the left ONLY. Now click the glowing empty d1 square on the right!");
    } else {
      stepEl.className = "badge green vdemo-step";
      stepEl.textContent = "Solved!";
      playedEl.textContent = "41. f6+ Kh8  42. Rd8#";
      hintBtn.disabled = showBtn.disabled = true;
      setCaption("ok", "YES! Even though d1 looks empty on the right board, after 40. Rd1 your rook was already on d1 — so d1 → d8 is 42. Rd8#!");
    }
  }

  function clearMarks() {
    frozenBoard?.removeMarkers();
    actualBoard?.removeMarkers();
    showTap(null);
  }

  function playFirstMove() {
    stage = 1;
    source = null;
    clearMarks();
    actualBoard.setPosition(AFTER_F6, true);
    syncUI();
    replyTimer = setTimeout(() => {
      actualBoard.setPosition(AFTER_KH8, true);
      actualBoard.addMarker(MARKER_TYPE.framePrimary, "h8");
      stage = 2;
      syncUI();
    }, 850);
  }

  function playSecondMove() {
    stage = 3;
    source = null;
    clearMarks();
    actualBoard.setPosition(MATE_FEN, true);
    actualBoard.addMarker(MARKER_TYPE.framePrimary, "d8");
    syncUI();
  }

  function handleSquare({ square }) {
    if (!square || stage === 1 || stage === 3) return;
    const expectedFrom = stage === 0 ? "f5" : "d1";
    const expectedTo = stage === 0 ? "f6" : "d8";

    if (!source) {
      if (square === expectedFrom) {
        source = square;
        clearMarks();
        frozenBoard.addMarker(MARKER_TYPE.framePrimary, square);
        actualBoard.addMarker(MARKER_TYPE.framePrimary, square);
        showTap(expectedTo);
        if (stage === 2) {
          setCaption("ok", "YES! d1 looks empty on the right because the rook moved there on 40. Rd1. Now click the glowing d8 square!");
        } else {
          setCaption("info", "f5 selected — now click the glowing f6 square to give check!");
        }
        return;
      }
      if (stage === 2 && square === "c1") {
        setCaption("bad", "Close! The rook was on c1 BEFORE 40. Rd1. Click the glowing d1 square (looks empty!) — it already moved there.");
        return;
      }
      setCaption("bad", `Not quite — click the glowing ${expectedFrom} square on the right board.`);
      return;
    }

    if (square === source) {
      source = null;
      clearMarks();
      showTap(expectedFrom);
      actualBoard.addMarker(MARKER_TYPE.framePrimary, expectedFrom);
      return;
    }

    if (source === expectedFrom && square === expectedTo) {
      if (stage === 0) playFirstMove();
      else playSecondMove();
      return;
    }

    source = null;
    clearMarks();
    showTap(expectedFrom);
    actualBoard.addMarker(MARKER_TYPE.framePrimary, expectedFrom);
    setCaption("bad", `Try again — click ${expectedFrom} then ${expectedTo} on the right board.`);
  }

  function ensureBoards() {
    if (actualBoard && frozenBoard) return;
    const settings = { ...readSettings(), coords: true, animation: true };
    actualBoard = createBoard(actualEl, { position: REAL_START, orientation: "w", settings, force2d: true });
    frozenBoard = createBoard(frozenEl, { position: FROZEN_FEN, orientation: "w", settings, force2d: true });
    frozenBoard.enableSquareSelect("click", handleSquare);
  }

  function reset() {
    clearTimeout(replyTimer);
    ensureBoards();
    stage = 0;
    source = null;
    clearMarks();
    actualBoard.setPosition(REAL_START, false);
    frozenBoard.setPosition(FROZEN_FEN, false);
    syncUI();
  }

  hintBtn.onclick = () => {
    if (stage !== 0 && stage !== 2) return;
    const sq = source
      ? (stage === 0 ? "f6" : "d8")
      : (stage === 0 ? "f5" : "d1");
    showTap(sq);
    if (stage === 2 && !source) {
      actualBoard.addMarker(MARKER_TYPE.framePrimary, "d1");
      setCaption("info", "Hint: click the empty d1 square on the right (the rook is actually on d1 on the left!).");
    } else {
      setCaption("info", `Hint: click ${sq} on the right board.`);
    }
  };

  showBtn.onclick = () => {
    if (stage === 0) playFirstMove();
    else if (stage === 2) playSecondMove();
  };

  container.querySelector('[data-demo="restart"]').onclick = reset;

  reset();
  return {
    play: () => {},
    pause: () => clearTimeout(replyTimer),
    reset,
    destroy: () => {
      clearTimeout(replyTimer);
      frozenBoard?.disableSquareSelect("click");
      actualBoard?.destroy();
      frozenBoard?.destroy();
      actualBoard = frozenBoard = null;
    },
  };
}
