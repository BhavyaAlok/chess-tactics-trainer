import { rememberExit } from "./database.js";
import { perCorrect } from "./runs.js";
import { Training } from "./training.js";
const training = new Training();
import {
  FEN,
  INPUT_EVENT_TYPE,
} from "../vendor/cm-chessboard/src/Chessboard.js";
import { Chess } from "../vendor/chess.js";
import { readSettings, writeSettings } from "./settings.js";
import { SET_PACKS, normalizePack, showsThemes } from "./packs.js";
import {
  apiJson,
  appUrl,
  clientRating,

  isStaticMode,
  setLabel,
} from "./backend.js";
import {
  ARROW_TYPE,
  clearAnnotations,
  clearLegalMoveHints,
  createBoard,
  showLegalMoveHints,
  showPromotionDialog,
  tryProbeMove,
} from "./board_utils.js";

const TRACK_LABELS = {
  mate_in_1: "Mate in 1",
  mate_in_2: "Mate in 2",
  fork: "Double attack / fork",
  pin_skewer_xray: "Pin / Skewer / X-ray",
  discovered: "Discovered attack / check",
  deflection: "Deflection / Attraction / Removal of defence",
  trapped_piece: "Trapped piece",
  zwischenzug: "Zwischenzug",
  clearance_interference: "Clearance / Interference",
  sacrifice: "Sacrifices (Fun)",
  attacking: "Attacking the king",
  defensive: "Defensive",
  zugzwang_quiet: "Zugzwang / Quiet moves",
  extra: "Extra tactics",
};

const SUBTHEME_LABELS = {
  pin: { label: "Pin", theme: "pin" },
  skewer: { label: "Skewer", theme: "skewer" },
  xray_attack: { label: "X-ray attack", theme: "xRayAttack" },
  discovered_check: { label: "Discovered check", theme: "discoveredCheck" },
  discovered_attack: { label: "Discovered attack", theme: "discoveredAttack" },
  deflection: { label: "Deflection", theme: "deflection" },
  attraction: { label: "Attraction", theme: "attraction" },
  remove_defender: { label: "Removal of defence", theme: "capturingDefender" },
  clearance: { label: "Clearance", theme: "clearance" },
  interference: { label: "Interference", theme: "interference" },
  f_sac: { label: "f7 / f2 sacrifice", theme: "attackingF2F7" },
  g_h_sac: { label: "g7 / h7 sacrifice", theme: "attackingF2F7" },
  king_cover: { label: "Kingside attack", theme: "kingsideAttack" },
  queenside_attack: { label: "Queenside attack", theme: "queensideAttack" },
  exposed_king: { label: "Exposed king", theme: "exposedKing" },
  draw_trick: { label: "Drawing trick / equality", theme: "equality" },
  defensive_move: { label: "Defensive move", theme: "defensiveMove" },
  zugzwang: { label: "Zugzwang", theme: "zugzwang" },
  quiet_move: { label: "Quiet move", theme: "quietMove" },
};

const TRACK_SINGLE_THEME = {
  mate_in_1: "mateIn1",
  mate_in_2: "mateIn2",
  fork: "fork",
  trapped_piece: "trappedPiece",
  zwischenzug: "intermezzo",
  sacrifice: "sacrifice",
};

const trackLabelsEl = document.getElementById("track-labels-data");
if (trackLabelsEl?.textContent) {
  try {
    Object.assign(TRACK_LABELS, JSON.parse(trackLabelsEl.textContent));
  } catch {
    /* ignore malformed inline labels */
  }
}

const $ = (id) => document.getElementById(id);
const root = $("trainer");
const qs = new URLSearchParams(location.search);
const hasQsCfg = qs.has("pack") || qs.has("mode");
const rawPack = (hasQsCfg ? qs.get("pack") : root.dataset.pack) || "";
const cfg = {
  trial: rawPack === "p1_tagged" && /^[1-4]$/.test(qs.get("trial")) ? Number(qs.get("trial")) : 0,
  pack: normalizePack(rawPack),
  track: (hasQsCfg ? qs.get("track") : root.dataset.track) || "",
  mode: (hasQsCfg ? qs.get("mode") : root.dataset.mode) || "",
  filter: (hasQsCfg ? qs.get("filter") : root.dataset.filter) || "all",
  start: (hasQsCfg ? qs.get("start") : root.dataset.start) || "",
  set: (hasQsCfg ? qs.get("set") : root.dataset.set) || "",
};

let settings = readSettings();
let board;
let deck = [];
let idx = 0;
let puzzle = null;
let item = null;
let game = null;
let ply = 0;
let wrongMoves = 0;
let hints = 0;
let solved = false;
let locked = true;
let flipped = false;
let startedAt = 0;
let timerId = null;
let advanceTimer = null;
let pendingPromotion = null;
let audioCtx = null;
let session = null;
let missed = [];
let analysisCache = null;
let history = [];
let viewIdx = 0;
let deckMeta = {};
let timeLimit = 0;
let timedOut = false;

const el = {
  timer: $("timer"),
  badge: $("puzzle-badge"),
  title: $("puzzle-title"),
  meta: $("meta-row"),
  prompt: $("prompt"),
  noteBeforeBox: $("note-before-box"),
  noteBeforeText: $("note-before-text"),
  noteAfterBox: $("note-after-box"),
  noteAfterText: $("note-after-text"),
  feedback: $("feedback"),
  deckBar: $("deck-bar"),
  deckLabel: $("deck-label"),
  deckCount: $("deck-count"),
  prevPuzzle: $("prev-puzzle-btn"),
  browseDeck: $("browse-deck-btn"),
  browseDeckHead: $("browse-deck-head-btn"),
  jumpInput: $("deck-jump-input"),
  jumpBtn: $("deck-jump-btn"),
  deckBrowser: $("deck-browser"),
  deckBrowserTitle: $("deck-browser-title"),
  deckBrowserList: $("deck-browser-list"),
  deckBrowserClose: $("deck-browser-close"),
  playRating: $("play-rating"),
  playTag: $("play-tag"),
  playSepRating: $("play-sep-rating"),
  playSepTag: $("play-sep-tag"),
  playMovesList: $("play-moves-list"),
  playPeekText: $("play-peek-text"),
  playMobileTitle: $("play-mobile-title"),
  playMobileCount: $("play-mobile-count"),
  playBackMobile: $("play-back-mobile"),
  pips: $("move-progress"),
  hint: $("hint-btn"),
  solution: $("solution-btn"),
  skip: $("skip-btn"),
  next: $("next-btn"),
  sSolved: $("s-solved"),
  sMissed: $("s-missed"),
  turn: $("turn-badge"),
  turnBar: $("turn-bar"),
  turnNext: $("turn-next-btn"),
  lastMove: $("last-move"),
  navFirst: $("nav-first"),
  navPrev: $("nav-prev"),
  navNext: $("nav-next"),
  navLast: $("nav-last"),
  clearArrows: $("clear-arrows-btn"),
  promo: $("promotion"),
  summary: $("summary"),
  analysisBtn: $("analysis-btn"),
  analysisPanel: $("analysis-panel"),
  analysisLichess: $("analysis-lichess"),
  analysisLichessPgn: $("analysis-lichess-pgn"),
  analysisChesscom: $("analysis-chesscom"),
  analysisCopyFen: $("analysis-copy-fen"),
};

let carried = 0;
function pauseClock() {
  if (startedAt) carried += performance.now() - startedAt;
  startedAt = 0;
}
function elapsedMs() { return Math.round(elapsedSeconds() * 1000); }

function wait(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

function fmtTime(seconds) {
  const s = Math.max(0, Math.floor(seconds));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
}

function elapsedSeconds() {
  return (carried + (startedAt ? performance.now() - startedAt : 0)) / 1000;
}

function setFeedback(kind, text) {
  el.feedback.className = `feedback ${kind}${el.feedback.classList.contains("play-feedback") ? " play-feedback" : ""}`;
  el.feedback.textContent = text;
  updatePeekText();
}

function setRating(value) {
  window.CTP.rating = value;
  const node = document.querySelector(".rating-chip .value");
  if (node) node.textContent = value;
}

function tone(freq, duration = 0.07, type = "sine", volume = 0.045) {
  if (!settings.sound) return;
  try {
    audioCtx ||= new (window.AudioContext || window.webkitAudioContext)();
    const osc = audioCtx.createOscillator();
    const gain = audioCtx.createGain();
    osc.type = type;
    osc.frequency.value = freq;
    gain.gain.value = volume;
    osc.connect(gain);
    gain.connect(audioCtx.destination);
    osc.start();
    osc.stop(audioCtx.currentTime + duration);
  } catch {
    /* audio is optional */
  }
}

function shake() {
  const shell = document.querySelector(".board-shell");
  if (!shell) return;
  shell.classList.remove("shake");
  void shell.offsetWidth;
  shell.classList.add("shake");
  setTimeout(() => shell.classList.remove("shake"), 360);
}

function updateTimerLabel() {
  if (!timeLimit) {
    el.timer.textContent = fmtTime(elapsedSeconds());
    el.timer.classList.remove("low");
    return;
  }
  const left = Math.max(0, timeLimit - elapsedSeconds());
  el.timer.textContent = fmtTime(Math.ceil(left));
  el.timer.classList.toggle("low", left <= 60);
}

function startTimer() {
  stopTimer();
  updateTimerLabel();
  timerId = setInterval(() => {
    if (!startedAt || solved) return;
    updateTimerLabel();
    if (timeLimit && !timedOut && !locked && elapsedSeconds() >= timeLimit) {
      expirePuzzle();
    }
  }, 250);
}

function stopTimer() {
  if (timerId) clearInterval(timerId);
  timerId = null;
}

function expirePuzzle() {
  if (solved || timedOut || !puzzle) return;
  timedOut = true;
  stopTimer();
  setFeedback("bad", "Time's up — revealing the solution.");
  tone(220, 0.2, "square");
  revealSolution(true);
}

function setupBoard() {
  board = createBoard($("board"), {
    position: FEN.empty,
    orientation: "w",
    settings,
    annotator: true,
    markers: true,
  });
  window.__ctpBoard = board;
}

function clearUserAnnotations() {
  clearAnnotations(board);
}

function updateSessionStats() {
  el.sSolved.textContent = session.solved;
  el.sMissed.textContent = session.missed;
  if (training.row) training.render();
}

function deckTitle() {
  if (cfg.trial) return "Trial · Set " + cfg.trial;
  if (cfg.mode) return "Mistake Notebook";
  if (cfg.pack === "p1_tagged") return "Tagged check";
  if (cfg.pack === "p1_mixed") return "Untagged test";
  if (cfg.pack === "pre") {
    return cfg.set ? `Pre-alignment · Set ${cfg.set}` : "Pre-alignment";
  }
  if (cfg.pack === "p2_1") {
    return cfg.track && cfg.track !== "all"
      ? TRACK_LABELS[cfg.track] || "Thematic Practice"
      : "All Thematic Practice";
  }
  if (cfg.pack === "p3_1") return `Daily Mixed Sets · Set ${cfg.set || 1}`;
  if (cfg.pack === "p3_2") return `Mixed Ladder · ${setLabel(cfg.pack, cfg.set || 1)}`;
  if (cfg.pack === "p3_3") return `Final Practice Test · ${setLabel(cfg.pack, cfg.set || 1)}`;
  return cfg.pack || "Review";
}

function primaryTagInfo(p) {
  if (!p || (p.pack !== "p2_1" && p.pack !== "p1_tagged" && p.pack !== "pre")) {
    return { label: "", theme: null };
  }
  const sub = p.subtheme ? SUBTHEME_LABELS[p.subtheme] : null;
  if (sub) return sub;
  const themes = new Set(p.themes || []);
  for (const [key, info] of Object.entries(SUBTHEME_LABELS)) {
    if (themes.has(info.theme)) return info;
  }
  return {
    label: TRACK_LABELS[p.track] || "Part 1",
    theme: TRACK_SINGLE_THEME[p.track] || p.track || null,
  };
}

function puzzleTitle() {
  if (!puzzle) return "Loading…";
  if (cfg.trial) return "Trial puzzle #" + (idx+1);
  if (SET_PACKS.has(puzzle.pack)) {
    const set = puzzle.set_index || cfg.set || 1;
    return `${setLabel(puzzle.pack, set)} · Puzzle ${puzzle.set_position || idx + 1}`;
  }
  if (puzzle.pack === "p2_1" || puzzle.pack === "p1_tagged") return `Puzzle #${idx + 1}`;
  if (puzzle.pack === "p1_mixed") return `Test puzzle #${idx + 1}`;
  return `Review puzzle ${idx + 1}`;
}

function renderPips() {
  if (!puzzle) return;
  if (puzzle.pack === "p2_1" || puzzle.pack === "p1_tagged") {
    const total = puzzle.solver_moves || 0;
    const done = Math.ceil(ply / 2);
    const bits = [];
    for (let i = 0; i < total; i++) {
      const cls = i < done ? "pip done" : i === done ? "pip now" : "pip";
      bits.push(`<span class="${cls}"></span>`);
    }
    el.pips.innerHTML = `${bits.join("")}<span class="tiny muted" style="margin-left:6px">${
      Math.min(done + 1, total)
    } / ${total}</span>`;
  } else {
    el.pips.innerHTML = "";
  }
}

function updatePlayRating(rating = null) {
  if (!el.playRating) return;
  if (rating != null) {
    el.playRating.textContent = `Rating ${rating}`;
    el.playRating.hidden = false;
    if (el.playSepRating) el.playSepRating.hidden = false;
  } else {
    el.playRating.textContent = "";
    el.playRating.hidden = true;
    if (el.playSepRating) el.playSepRating.hidden = true;
  }
  updatePeekText();
}

function updatePlayTag(reveal = null) {
  if (!el.playTag) return;
  if (!puzzle) {
    el.playTag.textContent = "";
    el.playTag.hidden = true;
    if (el.playSepTag) el.playSepTag.hidden = true;
    updatePeekText();
    return;
  }
  const canShow = showsThemes(puzzle.pack, Boolean(reveal)) || cfg.mode === "mistakes";
  if (!canShow) {
    el.playTag.textContent = "";
    el.playTag.hidden = true;
    if (el.playSepTag) el.playSepTag.hidden = true;
    updatePeekText();
    return;
  }
  const info = primaryTagInfo(puzzle);
  const label =
    info.label ||
    (puzzle.track ? TRACK_LABELS[puzzle.track] : "") ||
    (reveal?.themes?.length ? reveal.themes[0] : "") ||
    (puzzle.themes?.length ? puzzle.themes[0] : "");
  if (label) {
    el.playTag.textContent = label;
    el.playTag.hidden = false;
    if (el.playSepTag) el.playSepTag.hidden = false;
  } else {
    el.playTag.textContent = "";
    el.playTag.hidden = true;
    if (el.playSepTag) el.playSepTag.hidden = true;
  }
  updatePeekText();
}

function renderMeta(reveal = null) {
  if (!puzzle) return;
  const rating = reveal?.rating ?? puzzle.rating;
  updatePlayRating(rating);
  updatePlayTag(reveal);
  const chips = [];
  const titleText = ($("play-title")?.textContent || "").toLowerCase();
  if (puzzle.mate_in && !titleText.includes(`mate in ${puzzle.mate_in}`)) {
    chips.push(`<span class="badge yellow">Mate in ${puzzle.mate_in}</span>`);
  }
  const themes = reveal?.themes ?? puzzle.themes;
  if (themes) {
    for (const t of themes.slice(0, 6)) chips.push(`<span class="theme">${t}</span>`);
  }
  if (!reveal) {
    if (item?.state === "solved") chips.push('<span class="badge green">solved before</span>');
    else if (item?.state === "failed") chips.push('<span class="badge red">failed</span>');
  }
  el.meta.innerHTML = chips.join("");
}

function setOrientation() {
  if (!puzzle) return;
  const color = flipped
    ? puzzle.orientation === "w"
      ? "b"
      : "w"
    : puzzle.orientation;
  board.setOrientation(color, true);
  const white = puzzle.orientation === "w";
  el.turnBar.classList.toggle("turn-w", white);
  el.turnBar.classList.toggle("turn-b", !white);
  el.turn.innerHTML = white
    ? '<span class="turn-shape white-sq" aria-hidden="true"></span><span>White to move</span>'
    : '<span class="turn-shape black-tri" aria-hidden="true"></span><span>Black to move</span>';
}

function renderNotes(beforeText, afterText) {
  if (beforeText) {
    el.noteBeforeText.textContent = beforeText;
    el.noteBeforeBox.classList.remove("hidden");
  } else {
    el.noteBeforeText.textContent = "";
    el.noteBeforeBox.classList.add("hidden");
  }
  if (afterText) {
    el.noteAfterText.textContent = afterText;
    el.noteAfterBox.classList.remove("hidden");
  } else {
    el.noteAfterText.textContent = "";
    el.noteAfterBox.classList.add("hidden");
  }
}

function formatMoveToken(entry) {
  if (!entry) return "";
  if (entry.san) return entry.san;
  return (entry.label || "").replace(/^(You|Solution):\s*/i, "");
}

function renderMoveList() {
  if (!el.playMovesList) return;
  el.playMovesList.innerHTML = "";
  const plies = history.slice(1);
  if (!plies.length) {
    const empty = document.createElement("span");
    empty.className = "play-moves-empty";
    empty.textContent = "No moves yet";
    el.playMovesList.append(empty);
    return;
  }
  // Build standard numbered rows using the starting position's side & move number.
  const fields = (history[0]?.fen || "").split(" ");
  let moveNum = Number(fields[5]) || 1;
  let whiteToMove = fields[1] !== "b";
  const rows = [];
  plies.forEach((item, i) => {
    const stepIdx = i + 1;
    const text = formatMoveToken(item);
    if (whiteToMove) {
      rows.push({ num: moveNum, white: { text, idx: stepIdx }, black: null });
      whiteToMove = false;
    } else {
      if (!rows.length) {
        rows.push({ num: moveNum, white: null, black: { text, idx: stepIdx } });
      } else {
        rows[rows.length - 1].black = { text, idx: stepIdx };
      }
      whiteToMove = true;
      moveNum += 1;
    }
  });
  rows.forEach((row) => {
    const div = document.createElement("div");
    div.className = "play-move-row";
    const num = document.createElement("span");
    num.className = "mv-num";
    num.textContent = `${row.num}.`;
    div.append(num);
    if (row.white) {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "play-move-btn" + (viewIdx === row.white.idx ? " is-active" : "");
      btn.textContent = row.white.text;
      btn.addEventListener("click", () => showHistoryStep(row.white.idx));
      div.append(btn);
    } else {
      const blank = document.createElement("span");
      blank.className = "play-move-blank";
      blank.textContent = "…";
      div.append(blank);
    }
    if (row.black) {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "play-move-btn" + (viewIdx === row.black.idx ? " is-active" : "");
      btn.textContent = row.black.text;
      btn.addEventListener("click", () => showHistoryStep(row.black.idx));
      div.append(btn);
    } else {
      const blank = document.createElement("span");
      blank.className = "play-move-blank";
      div.append(blank);
    }
    el.playMovesList.append(div);
  });
  el.playMovesList.parentElement?.scrollTo({ top: el.playMovesList.parentElement.scrollHeight });
}

function updatePeekText() {
  if (!el.playPeekText) return;
  const parts = [];
  const last = history.length > 1 ? history[history.length - 1] : null;
  if (last) {
    parts.push(formatMoveToken(last));
  } else if (el.feedback?.textContent) {
    parts.push(el.feedback.textContent.trim());
  }
  if (el.playRating && !el.playRating.hidden && el.playRating.textContent) {
    parts.push(el.playRating.textContent);
  }
  if (el.playTag && !el.playTag.hidden && el.playTag.textContent) {
    parts.push(el.playTag.textContent);
  }
  el.playPeekText.textContent = parts.filter(Boolean).join(" · ") || "Your move.";
}

function setLastMove(text) {
  if (el.lastMove) {
    el.lastMove.textContent = text || "—";
    el.lastMove.hidden = true;
  }
  renderMoveList();
  updatePeekText();
}

function updateMoveNav() {
  const maxIdx = Math.max(0, history.length - 1);
  if (el.navFirst) el.navFirst.disabled = viewIdx <= 0;
  if (el.navPrev) el.navPrev.disabled = viewIdx <= 0;
  if (el.navNext) el.navNext.disabled = viewIdx >= maxIdx;
  if (el.navLast) el.navLast.disabled = viewIdx >= maxIdx;
}

async function showHistoryStep(nextIdx) {
  if (!history.length || !puzzle) return;
  const maxIdx = history.length - 1;
  viewIdx = Math.max(0, Math.min(nextIdx, maxIdx));
  const step = history[viewIdx];
  await board.setPosition(step.fen, true);
  const atLatest = viewIdx === maxIdx;
  if (atLatest) {
    setLastMove(step.label || "—");
    if (!solved && !locked) {
      board.enableMoveInput(handleInput, puzzle.orientation);
    }
  } else {
    board.disableMoveInput();
    setLastMove(`${step.label || "Start"} (${viewIdx}/${maxIdx})`);
  }
  updateMoveNav();
}

function syncPlayHeader(data) {
  const backLink = $("play-back-link");
  if (backLink) {
    const dest =
      cfg.pack === "pre"
        ? "/prealignment"
        : cfg.pack === "p2_1"
          ? "/phase2"
          : cfg.pack === "p1_tagged" || cfg.pack === "p1_mixed"
            ? "/phase1"
            : cfg.pack === "p3_1"
              ? "/phase3/1"
              : cfg.pack === "p3_2"
                ? "/phase3/2"
                : cfg.pack === "p3_3"
                  ? "/phase3/3"
                  : "/review";
    backLink.href = appUrl(dest);
    if (el.playBackMobile) el.playBackMobile.href = appUrl(dest);
  }
  const navTarget =
    cfg.mode === "mistakes"
      ? "/review"
      : cfg.pack === "p1_tagged" || cfg.pack === "p1_mixed"
        ? "/phase1"
        : cfg.pack === "p2_1"
          ? "/phase2"
          : cfg.pack === "p3_1" || cfg.pack === "p3_2" || cfg.pack === "p3_3"
            ? "/phase3"
            : cfg.pack === "pre"
              ? "/prealignment"
              : null;
  if (navTarget) {
    const targetPath = appUrl(navTarget).replace(/\/+$/, "") || "/";
    document.querySelectorAll(".sidebar .nav a").forEach((a) => {
      const hrefPath = new URL(a.href, location.origin).pathname.replace(/\/+$/, "") || "/";
      a.classList.toggle("active", hrefPath === targetPath);
    });
  }
  const deckBadge = $("deck-badge");
  const badgeTone =
    cfg.pack === "p3_3" || cfg.pack === "p1_mixed"
      ? "purple"
      : cfg.pack === "pre"
        ? "yellow"
        : cfg.pack === "p3_1" || cfg.pack === "p3_2" || cfg.pack === "p1_tagged"
          ? "blue"
          : "green";
  const badgeText = cfg.mode
    ? cfg.mode
    : cfg.pack === "p1_tagged"
      ? "TAGGED CHECK"
      : cfg.pack === "p1_mixed"
        ? "UNTAGGED TEST"
        : cfg.pack === "p2_1"
          ? "PRACTICE"
          : cfg.pack === "p3_1" || cfg.pack === "p3_2" || cfg.pack === "p3_3"
            ? `SET ${cfg.set || 1}`
            : cfg.pack === "pre"
              ? `PRE · SET ${cfg.set || 1}`
              : cfg.pack
                ? cfg.pack.toUpperCase()
                : "review";
  if (el.badge) {
    el.badge.className = `badge ${badgeTone}`;
    el.badge.textContent = badgeText;
  }
  if (deckBadge) {
    deckBadge.className = `badge ${badgeTone}`;
    deckBadge.textContent = badgeText;
  }
  const fBadge = $("filter-badge");
  const fSelect = $("filter-select");
  if (cfg.mode) {
    if (fBadge) {
      fBadge.textContent = cfg.filter;
      fBadge.classList.remove("hidden");
    }
    fSelect?.classList.add("hidden");
  } else {
    fBadge?.classList.add("hidden");
    if (fSelect) {
      fSelect.classList.remove("hidden");
      fSelect.value = cfg.filter;
    }
  }
  if (data.title) {
    const h1 = $("play-title") || document.querySelector(".play-head h1");
    if (h1) h1.textContent = data.title;
    if (el.playMobileTitle) el.playMobileTitle.textContent = data.title;
    document.title = `${data.title} · Tactics`;
  }
  const sub = $("play-subtitle");
  if (sub) sub.classList.add("hidden");
  if (sub && hasQsCfg) {
    if (cfg.mode === "mistakes") {
      sub.textContent = "Solve independently twice to resolve a failure.";
      sub.classList.remove("hidden");
    } else if (cfg.pack === "p2_1" && cfg.track === "all") {
      sub.textContent = "All tracks interleaved by ascending rating.";
    } else if (cfg.pack === "p2_1") {
      sub.textContent = "Sorted by ascending rating with a gradual ramp toward the top.";
    } else if (cfg.pack === "p1_tagged") {
      sub.textContent = "Unrated 50-puzzle motif check.";
    } else if (cfg.pack === "p1_mixed") {
      sub.textContent = "Unrated 100-puzzle shuffled test.";
    } else if (cfg.pack === "pre") {
      sub.textContent = `Rated set ${cfg.set || 1} of 10 · 6 puzzles · 10:00 per puzzle.`;
    } else if (cfg.pack === "p3_1" || cfg.pack === "p3_2" || cfg.pack === "p3_3") {
      const totalSets = deckMeta.sets || (cfg.pack === "p3_1" ? 180 : 123);
      sub.textContent = `Set ${cfg.set || 1} of ${totalSets} · ${deck.length} puzzles`;
    }
  }
}

async function loadDeck() {
  if (SET_PACKS.has(cfg.pack) && !cfg.set) cfg.set = "1";
  const params = new URLSearchParams();
  if (cfg.mode) {
    params.set("mode", cfg.mode);
    if (cfg.pack) params.set("pack", cfg.pack);
    if (cfg.track) params.set("track", cfg.track);
  } else {
    params.set("pack", cfg.pack);
    if (cfg.track) params.set("track", cfg.track);
    if (SET_PACKS.has(cfg.pack)) params.set("set", cfg.set || "1");
  }
  params.set("filter", "all");

  const data = await apiJson(`/api/deck?${params}`);
  deck = data.items || [];
  deckMeta = data.meta || {};
  if (cfg.trial) {
    data.title = "Trial · Set " + cfg.trial;
    cfg.filter = "all";
  }
  syncPlayHeader(data);
  if (cfg.mode === "mistakes") {
    params.delete("mode");
    params.delete("filter");
    $("play-back-link").href = appUrl("/review" + (params.size ? "?" + params : ""));
    $("filter-select").hidden = true;
    if (qs.get("random") === "1") {
      for (let i = deck.length - 1; i > 0; i--) {
        const j = Math.floor(Math.random() * (i + 1));
        [deck[i], deck[j]] = [deck[j], deck[i]];
      }
      deck.forEach((item, i) => { item.index = i; });
    }
  }
  if (cfg.trial) {
    $("play-back-link").href = appUrl("/#trial");
    $("filter-select").hidden = true;
    $("deck-badge").textContent = "TRIAL";
    $("play-subtitle").textContent = [
      "A set contains nine puzzles. Move a piece to start. Nothing here affects your rating or progress.",
      "Hints, wrong moves and solutions count as failed. In regular training, solve twice to clear a failure.",
      "Leave at any time. Resume this run from Try the trainer on the home page.",
      "A run counts each puzzle once. Replay freely or finish all nine to compare runs."
    ][cfg.trial-1];
    $("play-subtitle").classList.remove("hidden");
  }

  session = {
    correct_ms: 0,
    solved: 0,
    missed: 0,
  };
  missed = [];
  updateSessionStats();

  if (!deck.length) {
    showEmpty();
    return;
  }

  const resume = await training.open(cfg, deck, data.title, deckMeta, async () => {
    await leavePuzzle();
    training.id = null;
  });
  if (!cfg.mode && cfg.filter !== "all") {
    deck = deck.filter(p => cfg.filter === p.state || (cfg.filter === "unsolved" && p.state !== "solved"));
    if (!deck.length) return showEmpty();
  }
  const saved = cfg.start || resume;
  if (saved) {
    const found = deck.findIndex((p) => p.id === saved);
    if (found >= 0) {
      idx = found;
      if (found > 0) window.toast(`Resumed at puzzle ${found + 1}`);
    }
  }
  await loadPuzzle();
}

function showEmpty() {
  el.badge.textContent = "EMPTY";
  el.title.textContent = "Nothing here";
  el.prompt.textContent = "This filter has no puzzles.";
  setFeedback("warn", "Try a different filter or another part.");
  el.hint.disabled = true;
  el.solution.disabled = true;
  el.skip.disabled = true;
  el.deckCount.textContent = "0 / 0";
  const playCountEmpty = $("play-count");
  if (playCountEmpty) playCountEmpty.textContent = "0 / 0";
  updatePlayRating(null);
  updatePlayTag(null);
  el.deckBar.style.width = "0%";
  el.turn.textContent = "—";
  el.turnBar.classList.remove("turn-w", "turn-b");
  el.turnNext.hidden = true;
}

async function loadPuzzle() {
  if (idx >= deck.length) return showSummary();
  item = deck[idx];
  let data;
  try {
    data = await apiJson(`/api/puzzle/${encodeURIComponent(item.id)}`);
  } catch {
    window.toast("Puzzle failed to load", true);
    return;
  }
  puzzle = data.puzzle;

  game = new Chess(puzzle.start_fen);
  ply = 0;
  wrongMoves = 0;
  hints = 0;
  solved = false;
  locked = false;
  timedOut = false;
  timeLimit =
    puzzle.pack === "pre"
      ? Number(deckMeta.time_limit_seconds || 600)
      : 0;
  pendingPromotion = null;
  el.promo.classList.add("hidden");
  analysisCache = null;
  closeAnalysis();

  carried = training.begin(item.id);

  board.disableMoveInput();
  board.removeArrows();
  board.removeMarkers?.();
  clearLegalMoveHints(board);
  flipped = false;
  await board.setPosition(puzzle.start_fen, false);
  setOrientation();
  board.enableMoveInput(handleInput, puzzle.orientation);

  el.badge.textContent = cfg.trial ? "TRIAL · SET " + cfg.trial :
    SET_PACKS.has(puzzle.pack)
      ? `SET ${puzzle.set_index || cfg.set || 1}`
      : puzzle.pack === "p2_1" || puzzle.pack === "p1_tagged"
        ? primaryTagInfo(puzzle).label.toUpperCase()
        : puzzle.pack === "p1_mixed"
          ? "TEST"
          : "REVIEW";
  el.title.textContent = puzzleTitle();
  const sideName = puzzle.orientation === "w" ? "White" : "Black";
  el.prompt.textContent =
    puzzle.mate_in != null
      ? `Find the mate for ${sideName}.`
      : `Find the best move for ${sideName}.`;
  renderNotes(puzzle.note_before || "", "");
  renderMeta();
  renderPips();
  history = [{ fen: puzzle.start_fen, label: "Start" }];
  viewIdx = 0;
  updateMoveNav();
  setLastMove("—");
  el.deckLabel.textContent = "Puzzle number";
  el.deckCount.textContent = `${idx + 1} / ${deck.length}`;
  const playCount = $("play-count");
  if (playCount) playCount.textContent = `${idx + 1} / ${deck.length}`;
  if (el.playMobileCount) el.playMobileCount.textContent = `${idx + 1}/${deck.length}`;
  el.deckBar.style.width = `${((idx + 1) / deck.length) * 100}%`;
  if (el.prevPuzzle) el.prevPuzzle.disabled = idx <= 0;
  if (el.jumpInput) {
    el.jumpInput.max = String(deck.length);
    el.jumpInput.value = String(idx + 1);
  }
  el.hint.disabled = false;
  el.solution.disabled = false;
  el.skip.disabled = false;
  el.skip.hidden = false;
  el.next.hidden = true;
  el.turnNext.hidden = true;
  el.timer.textContent = timeLimit ? fmtTime(timeLimit) : "0:00";
  el.timer.classList.remove("low");
  setFeedback("info", puzzle.pack === "p3_3" ? "First attempt is scored. Your move." : "Your move.");

  startedAt = document.hidden ? 0 : performance.now();
  startTimer();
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
  if (locked || solved || !puzzle) return false;

  const { squareFrom: from, squareTo: to } = event;
  const probe = tryProbeMove(game, from, to);
  if (!probe) return false;

  if (probe.isPromotion) {
    pendingPromotion = { from, to };
    showPromotion();
    return false;
  }
  submitMove(from, to, null);
  return true;
}

function showPromotion() {
  showPromotionDialog(el.promo, puzzle.orientation);
}

el.promo.querySelectorAll("[data-promo]").forEach((btn) => {
  btn.addEventListener("click", () => {
    if (!pendingPromotion) return;
    const { from, to } = pendingPromotion;
    pendingPromotion = null;
    el.promo.classList.add("hidden");
    submitMove(from, to, btn.dataset.promo);
  });
});

async function submitMove(from, to, promotion) {
  if (locked || solved || !puzzle) return;
  locked = true;
  clearLegalMoveHints(board);
  board.disableMoveInput();
  const preFen = game.fen();
  let previewFen = null;
  try {
    const preview = game.move({ from, to, promotion: promotion || undefined });
    if (preview) {
      previewFen = game.fen();
      game.undo();
      if (promotion || preview.flags.includes("k") || preview.flags.includes("q") || preview.flags.includes("e")) {
        board.setPosition(previewFen, false);
      }
    }
  } catch {
    /* ignore preview failures */
  }
  setFeedback("info", "Checking…");

  const uci = `${from}${to}${promotion || ""}`;
  try {
    const data = await training.send("/api/attempt", {
      puzzle_id:puzzle.id, uci, ply, elapsed_ms:elapsedMs(), hints, wrong_moves:wrongMoves,
    }, hints || wrongMoves ? "failed" : "solved");
    const v = data.validation;

    if (!v.correct) {
      if (v.legal) {
        wrongMoves += 1;
        await failVisit();
      }
      updateSessionStats();
      await board.setPosition(preFen, false);
      setFeedback(
        "bad",
        v.legal ? "Not the best move — try again." : "That move is not legal.",
      );
      shake();
      tone(170, 0.12, "square");
      locked = false;
      board.enableMoveInput(handleInput, puzzle.orientation);
      return;
    }

    tone(520, 0.06, "sine");
    board.removeArrows();
    board.removeMarkers?.();
    if (settings.board3d || previewFen !== v.fen_after) {
      await board.setPosition(v.fen_after, Boolean(settings.board3d && settings.animation > 0));
    }
    history.push({ fen: v.fen_after, label: v.san, san: v.san });
    viewIdx = history.length - 1;
    updateMoveNav();
    setLastMove(v.san);

    if (v.solved) {
      ply = v.next_ply;
      await handleSolved(data);
      return;
    }

    if (v.reply) {
      setFeedback("info", `${v.san} — correct. Opponent replies…`);
      if (settings.animation > 0) await wait(90);
      await board.setPosition(v.reply.fen, settings.animation > 0);
      history.push({ fen: v.reply.fen, label: v.reply.san, san: v.reply.san });
      viewIdx = history.length - 1;
      updateMoveNav();
      setLastMove(v.reply.san);
      ply = v.next_ply;
      game = new Chess(v.reply.fen);
      renderPips();
      setFeedback("info", "Your move.");
      locked = false;
      board.enableMoveInput(handleInput, puzzle.orientation);
    } else {
      ply = v.next_ply;
      locked = false;
      board.enableMoveInput(handleInput, puzzle.orientation);
    }
  } catch (err) {
    await board.setPosition(preFen, false);
    setFeedback("bad", err.message || "Move failed. Try again.");
    locked = false;
    board.enableMoveInput(handleInput, puzzle.orientation);
  }
}

async function handleSolved(data) {
  solved = true;
  locked = true;
  board.disableMoveInput();
  stopTimer();
  pauseClock();
  const seconds = elapsedSeconds();
  el.timer.textContent = fmtTime(seconds);
  el.timer.classList.remove("low");

  const clean = Boolean(data.first_try);
  if (clean) {
    session.solved += 1;
    session.correct_ms += training.saved;
  }
  else session.missed += 1;
  updateSessionStats();

  const ratingRecord = data.recorded || {};
  if (ratingRecord.rating_after) setRating(ratingRecord.rating_after);
  const delta = ratingRecord.delta || 0;
  const deltaText = delta > 0 ? ` +${delta}` : delta < 0 ? ` ${delta}` : "";

  if (!clean) {
    const missReason =
      hints > 0 && wrongMoves > 0
        ? "wrong move + hint"
        : hints > 0
          ? "hint used"
          : "wrong move";
    missed.push({
      label:
        puzzle.pack === "p2_1" || puzzle.pack === "pre"
          ? puzzleTitle()
          : puzzle.pack.toUpperCase(),
      rating: data.rating ?? puzzle.rating,
      themes: data.themes || [],
      note: missReason,
    });
    if (item) item.state = "failed";
  } else if (item) {
    item.state = "solved";
  }

  renderNotes(puzzle.note_before || "", data.note_after || "");
  renderMeta({ themes: data.themes, rating: data.rating });
  if (clean) {
    setFeedback(
      "ok",
      `Solved in ${fmtTime(seconds)}.${deltaText ? ` Rating${deltaText}.` : ""}`,
    );
    el.prompt.textContent = "Solved. Use ◀ ▶ to review moves, then continue.";
    tone(880, 0.09, "sine");
    setTimeout(() => tone(1175, 0.12, "sine", 0.035), 90);
  } else {
    setFeedback(
      "warn",
      `Completed in ${fmtTime(seconds)} — failed.${deltaText ? ` Rating${deltaText}.` : ""}`,
    );
    el.prompt.textContent = "Failed. Use ◀ ▶ to review moves, then continue.";
    tone(440, 0.1, "triangle");
  }
  showNext();
}

async function failVisit() {
  if (training.recorded) return;
  const result = await training.send("/api/finish", {
    puzzle_id:puzzle.id, result:"revealed", elapsed_ms:elapsedMs(), hints, wrong_moves:wrongMoves, ply,
  }, "failed");
  if (result.recorded?.rating_after) setRating(result.recorded.rating_after);
  item.state = "failed";
}

function showNext() {
  el.skip.hidden = true;
  el.next.hidden = false;
  // Also offered on the turn bar above the board, so phones need no scrolling.
  el.turnNext.hidden = false;
  el.hint.disabled = true;
  el.solution.disabled = true;
  if (settings.autonext) {
    clearTimeout(advanceTimer);
    advanceTimer = setTimeout(nextPuzzle, 1900);
  }
}

async function useHint() {
  if (!puzzle || locked || solved) return;
  locked = true;
  try {
    const h = await apiJson(
      `/api/hint?puzzle_id=${encodeURIComponent(puzzle.id)}&ply=${ply}`,
    );
    hints += 1;
    await failVisit();
    board.removeArrows();
    board.addArrow(ARROW_TYPE.info, h.from, h.to);
    const promo = h.promotion ? ` =${h.promotion.toUpperCase()}` : "";
    setFeedback("warn", `Hint: ${h.from} → ${h.to}${promo} — puzzle failed.`);
    tone(700, 0.07, "triangle");
  } catch (err) {
    window.toast(err.message || "Hint failed", true);
  } finally {
    locked = false;
  }
}

async function revealSolution(force = false) {
  if (!puzzle || locked || solved) return;
  if (!force && !confirm("Reveal the full solution? This counts as failed.")) return;
  locked = true;
  board.disableMoveInput();
  try {
    const data = await apiJson(
      `/api/solution?puzzle_id=${encodeURIComponent(puzzle.id)}&ply=${ply}`,
    );
    const fdata = await training.send("/api/finish", {
      puzzle_id:puzzle.id, result:"revealed", elapsed_ms:elapsedMs(), hints, wrong_moves:wrongMoves, ply,
    }, "failed");
    pauseClock();
    for (const step of data.moves) {
      await wait(360);
      let san = step.san || "";
      if (!san && step.uci && history.length) {
        try {
          const prev = new Chess(history[history.length - 1].fen);
          const mv = prev.move({
            from: step.uci.slice(0, 2),
            to: step.uci.slice(2, 4),
            promotion: step.uci[4],
          });
          if (mv?.san) san = mv.san;
        } catch { /* fall back to uci */ }
      }
      const label = san || step.uci;
      await board.setPosition(step.fen, true);
      history.push({ fen: step.fen, label, san: label });
      viewIdx = history.length - 1;
      updateMoveNav();
      setLastMove(label);
    }
    stopTimer();
    el.timer.classList.remove("low");
    solved = true;
    session.missed += 1;
    updateSessionStats();
    ply += data.moves.length;
    if (item) item.state = "failed";
    const fRating = fdata.recorded || {};
    if (fRating.rating_after) setRating(fRating.rating_after);
    const fDelta = fRating.delta || 0;
    const fDeltaText = fDelta > 0 ? ` +${fDelta}` : fDelta < 0 ? ` ${fDelta}` : "";
    renderNotes(puzzle.note_before || "", fdata.note_after || "");
    renderMeta({ themes: fdata.themes, rating: fdata.rating });
    missed.push({
      label:
        puzzle.pack === "p2_1" || puzzle.pack === "pre"
          ? puzzleTitle()
          : puzzle.pack.toUpperCase(),
      rating: fdata.rating ?? puzzle.rating,
      themes: fdata.themes || [],
      note: "failed",
    });

    setFeedback(
      "warn",
      `Failed. Solution shown.${fDeltaText ? ` Rating${fDeltaText}.` : ""}`,
    );
    el.prompt.textContent = "Failed. Study the line, then continue.";
    el.timer.textContent = fmtTime(elapsedSeconds());
    showNext();
  } catch (err) {
    setFeedback("bad", err.message || "Could not reveal the solution");
    locked = false;
    board.enableMoveInput(handleInput, puzzle.orientation);
  }
}

async function leavePuzzle() {
  if (!puzzle) return;
  pauseClock();
  if (!solved) await training.checkpoint(elapsedMs());
}

async function skipPuzzle() {
  if (advanceTimer) {
    clearTimeout(advanceTimer);
    advanceTimer = null;
  }
  await nextPuzzle();
}

async function nextPuzzle() {
  if ((locked && !solved) || $("run-choice").open) return;
  if (advanceTimer) {
    clearTimeout(advanceTimer);
    advanceTimer = null;
  }
  await leavePuzzle();
  const active = training.row.data.active;
  if (active) {
    const next = Array.from({length:deck.length}, (_,i) => (idx+i+1)%deck.length)
      .find(i => !active.results[deck[i].id]);
    if (next !== undefined) {
      idx = next;
      return loadPuzzle();
    }
    if (cfg.filter !== "all") {
      const url = new URL(location.href);
      url.searchParams.delete("filter");
      url.searchParams.delete("start");
      location.href = url;
      return;
    }
  }
  idx += 1;
  if (training.finished || idx >= deck.length) {
    await showSummary();
    return;
  }
  await loadPuzzle();
}

async function showSummary() {
  stopTimer();
  if (!session) return;
  const result = training.finished;
  const totalSeen = result?.total ?? (session.solved + session.missed);
  if (result) {
    session.solved = result.solved;
    session.missed = result.total - result.solved;
  }
  const pct = totalSeen ? Math.round((session.solved / totalSeen) * 100) : 0;
  const isLearnPack = cfg.pack === "p1_tagged" || cfg.pack === "p1_mixed";
  $("sum-solved").textContent = `${session.solved}/${totalSeen}`;
  $("sum-missed").textContent = `${session.missed}`;
  $("sum-accuracy").textContent = `${pct}%`;
  const ratingNow = window.CTP.rating;
  $("sum-rating").textContent = `${ratingNow}`;
  $("sum-rating").closest(".stat")?.classList.toggle("hidden", isLearnPack);
  $("summary-sub").textContent =
    (result ? "Run " + result.number : "Free practice") +
    " · Time per correct response " + perCorrect(result || {...session, total:totalSeen, elapsed_ms:session.correct_ms});

  const list = $("summary-list");
  list.innerHTML = "";
  if (result && session.missed) {
    const li = document.createElement("li");
    li.textContent = session.missed + " failed in this run." + (cfg.trial ? "" : " Review unresolved failures in the Mistake Notebook.");
    list.append(li);
  } else if (!result && missed.length) {
    for (const m of missed.slice(0, 12)) {
      const li = document.createElement("li");
      const left = document.createElement("span");
      left.textContent = `${m.label}${m.rating && !isLearnPack ? ` · ${m.rating}` : ""} · ${m.note}`;
      const right = document.createElement("span");
      right.className = "tiny muted";
      right.textContent = (m.themes || []).slice(0, 3).join(", ");
      li.append(left, right);
      list.append(li);
    }
    if (missed.length > 12) {
      const li = document.createElement("li");
      li.textContent = `…and ${missed.length - 12} more in Review`;
      list.append(li);
    }
  } else if (session.solved && !session.missed) {
    const li = document.createElement("li");
    li.textContent = "Clean sheet — every puzzle solved without mistakes or hints.";
    list.append(li);
  }

  let nextHref;
  let nextLabel;
  if (cfg.trial) {
    $("summary-review").hidden = true;
    nextHref = cfg.trial < 4 ? "/play?pack=p1_tagged&trial=" + (cfg.trial+1) : "/#trial";
    nextLabel = cfg.trial < 4 ? "Next trial set" : "Finish trial";
  } else if (cfg.mode) {
    nextHref = "/review";
    nextLabel = "Back to review";
  } else if (SET_PACKS.has(cfg.pack)) {
    const setCount = Number(deckMeta.sets || (cfg.pack === "pre" ? 10 : 51));
    const nextSet = Number(cfg.set || 1) + 1;
    if (nextSet <= setCount) {
      nextHref = `/play?pack=${cfg.pack}&set=${nextSet}`;
      nextLabel = `Start set ${nextSet}`;
    } else if (cfg.pack === "pre") {
      nextHref = "/prealignment";
      nextLabel = "Back to Pre-alignment";
    } else {
      const sub = cfg.pack.split("_")[1] || "1";
      nextHref = `/phase3/${sub}`;
      nextLabel = "Back to sets";
    }
  } else {
    nextHref = `/play?pack=${cfg.pack}${cfg.track ? `&track=${cfg.track}` : ""}`;
    nextLabel = "Play again";
  }
  $("summary-next").href = appUrl(nextHref);
  $("summary-next").textContent = nextLabel;
  $("summary-title").textContent = result
    ? (result.solved === result.total ? "Flawless run." : "Run complete.")
    : "Practice complete.";
  $("summary-eyebrow").textContent = deckTitle();
  el.summary.classList.remove("hidden");
}

$("summary-close").addEventListener("click", () => {
  el.summary.classList.add("hidden");
});

const filterSelect = $("filter-select");
if (filterSelect) {
  filterSelect.addEventListener("change", () => {
    const params = new URLSearchParams();
    if (cfg.mode) params.set("mode", cfg.mode);
    else {
      params.set("pack", cfg.pack);
      if (cfg.track) params.set("track", cfg.track);
      if (SET_PACKS.has(cfg.pack)) params.set("set", cfg.set || "1");
    }
    params.set("filter", filterSelect.value);
    location.href = appUrl(`/play?${params}`);
  });
}

async function jumpToPuzzle(targetIdx) {
  if (!deck.length || (locked && !solved)) return;
  if (advanceTimer) {
    clearTimeout(advanceTimer);
    advanceTimer = null;
  }
  await leavePuzzle();
  const bounded = Math.max(0, Math.min(targetIdx, deck.length - 1));
  idx = bounded;
  el.deckBrowser?.classList.add("hidden");
  closePlayMenu();
  await loadPuzzle();
}

function openDeckBrowser() {
  if (!el.deckBrowser || !el.deckBrowserList || !deck.length) return;
  el.deckBrowserTitle.textContent = `${deckTitle()} (${deck.length})`;
  el.deckBrowserList.innerHTML = "";
  const frag = document.createDocumentFragment();
  deck.forEach((entry, i) => {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = `deck-item-btn${i === idx ? " current" : ""}`;
    const dot = document.createElement("span");
    const active = training.row.data.active;
    const r = active?.results[entry.id];
    const status = active ? (r ? (r.solved ? "solved" : "failed") : "new") : entry.state;
    dot.className = "status-dot " + status;
    const num = document.createElement("span");
    num.textContent = `#${i + 1}`;
    const info = document.createElement("span");
    info.className = "tiny muted";
    info.textContent = entry.rating != null ? String(entry.rating) : entry.id;
    btn.append(dot, num, info);
    btn.addEventListener("click", () => jumpToPuzzle(i));
    frag.append(btn);
  });
  el.deckBrowserList.append(frag);
  el.deckBrowser.classList.remove("hidden");
  const curBtn = el.deckBrowserList.querySelector(".current");
  curBtn?.scrollIntoView({ block: "center" });
}

el.hint.addEventListener("click", useHint);
el.solution.addEventListener("click", revealSolution);
el.skip.addEventListener("click", skipPuzzle);
el.next.addEventListener("click", nextPuzzle);
el.turnNext.addEventListener("click", nextPuzzle);
el.clearArrows?.addEventListener("click", clearUserAnnotations);
el.navFirst?.addEventListener("click", () => showHistoryStep(0));
el.navPrev?.addEventListener("click", () => showHistoryStep(viewIdx - 1));
el.navNext?.addEventListener("click", () => showHistoryStep(viewIdx + 1));
el.navLast?.addEventListener("click", () => showHistoryStep(history.length - 1));
el.prevPuzzle?.addEventListener("click", () => jumpToPuzzle(idx - 1));
el.browseDeck?.addEventListener("click", openDeckBrowser);
el.browseDeckHead?.addEventListener("click", openDeckBrowser);
el.deckBrowserClose?.addEventListener("click", () => el.deckBrowser?.classList.add("hidden"));
el.jumpBtn?.addEventListener("click", () => {
  const n = Number.parseInt(el.jumpInput?.value || "", 10);
  if (Number.isFinite(n) && n >= 1 && n <= deck.length) jumpToPuzzle(n - 1);
  else window.toast(`Enter a number from 1 to ${deck.length}`, true);
});
el.jumpInput?.addEventListener("keydown", (event) => {
  if (event.key === "Enter") {
    event.preventDefault();
    el.jumpBtn?.click();
  }
});

$("flip-btn").addEventListener("click", () => {
  if (!puzzle) return;
  flipped = !flipped;
  setOrientation();
});

const toggle3dBtn = $("toggle-3d-btn");
function update3dButton() {
  if (!toggle3dBtn) return;
  const on = Boolean(settings.board3d);
  toggle3dBtn.setAttribute("aria-pressed", String(on));
  toggle3dBtn.classList.toggle("primary", on);
  toggle3dBtn.textContent = on ? "2D board" : "3D board";
}
if (toggle3dBtn) {
  update3dButton();
  toggle3dBtn.addEventListener("click", () => {
    settings.board3d = !settings.board3d;
    writeSettings(settings);
    update3dButton();
    const curFen = history[viewIdx]?.fen || game?.fen() || puzzle?.start_fen || FEN.empty;
    const curOrientation = board?.getOrientation?.() || (puzzle?.orientation ?? "w");
    board?.destroy?.();
    setupBoard();
    board.setOrientation(curOrientation, false);
    board.setPosition(curFen, false);
    if (puzzle && !solved && !locked && viewIdx === history.length - 1) {
      board.enableMoveInput(handleInput, puzzle.orientation);
    }
  });
}

$("sound-btn").addEventListener("click", () => {
  settings.sound = !settings.sound;
  writeSettings(settings);
  updateSoundButton();
  if (settings.sound) tone(620, 0.08);
});

function updateSoundButton() {
  $("sound-btn").textContent = settings.sound ? "♪ Sound on" : "♪ Sound off";
}

window.addEventListener("keydown", (event) => {
  const target = event.target;
  if (target && ["INPUT", "TEXTAREA", "SELECT"].includes(target.tagName)) return;
  if (!el.summary.classList.contains("hidden")) {
    if (event.key === "Escape") el.summary.classList.add("hidden");
    return;
  }
  if (el.deckBrowser && !el.deckBrowser.classList.contains("hidden")) {
    if (event.key === "Escape") el.deckBrowser.classList.add("hidden");
    return;
  }
  if (event.key === "Escape" && $("play-panel")?.classList.contains("is-open")) {
    setPlayDrawer(false);
    return;
  }
  if (event.key === "Escape" && document.body.classList.contains("play-fullscreen")) {
    setPlayFullscreen(false);
    return;
  }
  if (event.key === "Escape" && !$("play-menu")?.classList.contains("hidden")) {
    closePlayMenu();
    return;
  }
  if (event.key === "Escape" && !$("play-settings-menu")?.classList.contains("hidden")) {
    closePlaySettings();
    return;
  }
  if (!el.promo.classList.contains("hidden")) {
    if (event.key === "Escape") {
      el.promo.classList.add("hidden");
      pendingPromotion = null;
    }
    return;
  }
  if ($("run-choice").open) return;
  if (event.key === "ArrowLeft") {
    event.preventDefault();
    showHistoryStep(viewIdx - 1);
  } else if (event.key === "ArrowRight") {
    event.preventDefault();
    showHistoryStep(viewIdx + 1);
  } else if (event.key === "h" || event.key === "H") useHint();
  else if (event.key === "s" || event.key === "S") revealSolution();
  else if (event.key === "c" || event.key === "C" || event.key === "Escape") clearUserAnnotations();
  else if (
    (event.key === "n" || event.key === "N" || event.key === "Enter") &&
    !el.next.hidden
  )
    nextPuzzle();
});

function closeAnalysis() {
  el.analysisPanel.classList.add("hidden");
  el.analysisBtn.setAttribute("aria-expanded", "false");
}

async function ensureAnalysis() {
  if (!puzzle) throw new Error("No puzzle loaded");
  const key = `${puzzle.id}:${ply}`;
  if (analysisCache?.key === key) return analysisCache.data;
  const data = await apiJson(
    `/api/analysis?puzzle_id=${encodeURIComponent(puzzle.id)}&ply=${ply}`,
  );
  analysisCache = { key, data };
  return data;
}

el.analysisBtn.addEventListener("click", async () => {
  if (!el.analysisPanel.classList.contains("hidden")) {
    closeAnalysis();
    return;
  }
  el.analysisBtn.disabled = true;
  try {
    const data = await ensureAnalysis();
    el.analysisLichess.href = data.lichess_position;
    el.analysisLichessPgn.href = data.lichess_pgn;
    el.analysisChesscom.href = data.chesscom;
    el.analysisPanel.classList.remove("hidden");
    el.analysisBtn.setAttribute("aria-expanded", "true");
  } catch (err) {
    window.toast(err.message || "Analysis links are unavailable", true);
  } finally {
    el.analysisBtn.disabled = false;
  }
});

el.analysisCopyFen.addEventListener("click", async () => {
  try {
    const data = await ensureAnalysis();
    await navigator.clipboard.writeText(data.fen);
    window.toast("FEN copied");
    closeAnalysis();
  } catch (err) {
    window.toast(err.message || "Could not copy the FEN", true);
  }
});

document.addEventListener("click", (event) => {
  if (el.analysisPanel.classList.contains("hidden")) return;
  if (el.analysisPanel.contains(event.target) || el.analysisBtn.contains(event.target))
    return;
  closeAnalysis();
});

function closePlayMenu() {
  $("play-menu")?.classList.add("hidden");
  $("play-menu-btn")?.setAttribute("aria-expanded", "false");
}

function closePlaySettings() {
  $("play-settings-menu")?.classList.add("hidden");
  $("play-settings-btn")?.setAttribute("aria-expanded", "false");
}

function setPlayFullscreen(on) {
  document.body.classList.toggle("play-fullscreen", on);
  const btn = $("fullscreen-btn");
  if (btn) {
    btn.setAttribute("aria-pressed", String(on));
    btn.setAttribute("aria-label", on ? "Exit full screen" : "Full screen");
    btn.title = on ? "Exit full screen (Esc)" : "Full screen";
    btn.classList.toggle("is-active", on);
  }
}

$("play-menu-btn")?.addEventListener("click", (event) => {
  event.stopPropagation();
  const menu = $("play-menu");
  const open = menu.classList.contains("hidden");
  closePlaySettings();
  menu.classList.toggle("hidden", !open);
  $("play-menu-btn").setAttribute("aria-expanded", String(open));
});
$("play-settings-btn")?.addEventListener("click", (event) => {
  event.stopPropagation();
  const menu = $("play-settings-menu");
  const open = menu.classList.contains("hidden");
  closePlayMenu();
  menu.classList.toggle("hidden", !open);
  $("play-settings-btn").setAttribute("aria-expanded", String(open));
});
function setPlayDrawer(open) {
  const panel = $("play-panel");
  const backdrop = $("play-drawer-backdrop");
  const peek = $("play-drawer-peek");
  if (!panel) return;
  panel.classList.toggle("is-open", open);
  if (backdrop) backdrop.hidden = !open;
  peek?.setAttribute("aria-expanded", String(open));
}

$("play-drawer-peek")?.addEventListener("click", () => {
  setPlayDrawer(!$("play-panel")?.classList.contains("is-open"));
});
$("play-drawer-close")?.addEventListener("click", () => setPlayDrawer(false));
$("play-drawer-backdrop")?.addEventListener("click", () => setPlayDrawer(false));

const mobilePlayMq = window.matchMedia("(max-width: 959px)");
function syncPlayChromePlacement() {
  const mobileTools = $("play-mobile-tools");
  const timerRow = document.querySelector(".play-timer-row");
  const panelActions = document.querySelector(".play-panel-actions");
  const iconTools = $("play-icon-tools");
  const timerEl = el.timer;
  if (mobilePlayMq.matches) {
    if (mobileTools && timerEl && !mobileTools.contains(timerEl)) mobileTools.prepend(timerEl);
    if (mobileTools && iconTools && !mobileTools.contains(iconTools)) mobileTools.append(iconTools);
  } else {
    setPlayDrawer(false);
    if (timerRow && timerEl && !timerRow.contains(timerEl)) timerRow.prepend(timerEl);
    if (panelActions && iconTools && !panelActions.contains(iconTools)) panelActions.prepend(iconTools);
  }
}
syncPlayChromePlacement();
mobilePlayMq.addEventListener?.("change", syncPlayChromePlacement);

$("fullscreen-btn")?.addEventListener("click", () => {
  setPlayFullscreen(!document.body.classList.contains("play-fullscreen"));
});
document.addEventListener("click", (event) => {
  const menu = $("play-menu");
  if (menu && !menu.classList.contains("hidden") && !menu.contains(event.target) && !$("play-menu-btn")?.contains(event.target)) {
    closePlayMenu();
  }
  const settingsMenu = $("play-settings-menu");
  if (settingsMenu && !settingsMenu.classList.contains("hidden") && !settingsMenu.contains(event.target) && !$("play-settings-btn")?.contains(event.target)) {
    closePlaySettings();
  }
});

async function boot() {
  updateSoundButton();
  if (isStaticMode()) {
    setRating(clientRating());
  }
  window.CTP.ratingStart = window.CTP.rating;
  setupBoard();
  try {
    await loadDeck();
  } catch (err) {
    showEmpty();
    setFeedback("bad", err.message || "Could not load this deck.");
  }
}

function checkpoint() {
  if (puzzle && !solved) training.checkpoint(elapsedMs()).catch(() => {});
}
setInterval(checkpoint, 5000);
document.addEventListener("visibilitychange", () => {
  if (document.hidden) { pauseClock(); checkpoint(); }
  else if (puzzle && !solved && !startedAt) startedAt = performance.now();
});
window.addEventListener("pagehide", () => {
  pauseClock();
  if (puzzle && !solved) rememberExit(training.row, training.id, elapsedMs(), training.saved, training.free);
  checkpoint();
});
window.addEventListener("pageshow", e => { if (e.persisted) location.reload(); });
boot();
