import { Chess } from "../vendor/chess.js";
import { apiJson, appUrl, isStaticMode } from "./backend.js";
import { readSettings, writeSettings } from "./settings.js";
import { PACK_CODES, PACK_META } from "./packs.js";
import { rememberExit } from "./database.js";
import {
  bindBoard3DToggle,
  buildNumberedMoveRows,
  copyTextWithToast,
  createActiveClock,
  fmtClock,
  mountTrainerChrome,
} from "./trainer_chrome.js";
import { VisualizeSession, notation, notationMoves } from "./visualize/session.js";
import { mountVisualizeBoard } from "./visualize/board.js";
import { mountVisualizeDemo } from "./visualize_demo.js";
import { Training } from "./training.js";

const $ = id => document.getElementById(id);
const settings = readSettings();

let payload = JSON.parse($("visualize-payload").textContent);
let deck = payload.items || [];
let board, session, index = 0, cursor = 0;
let training = null;
let failed = false, assisted = false;

const fmtTime = fmtClock;
const clock = createActiveClock({
  onTick: ms => {
    $("timer").textContent = fmtTime(ms);
  },
  onCheckpoint: ms => {
    if (training && !training.replay && !training.recorded && session?.phase !== "review") {
      training.checkpoint(ms).catch(() => {});
    }
  },
});

const currentElapsed = () => clock.elapsed();
const stopTimer = () => clock.pause();
const resetTimer = (initialMs = 0) => clock.reset(initialMs);
const startTimer = (initialMs) => clock.start(initialMs);

function flushActiveVisit() {
  if (!training || !clock.isStarted() || session?.phase === "review") return;
  const ms = stopTimer();
  if (ms > training.saved) training.checkpoint(ms).catch(() => {});
}

function feedback(message, kind = "info") {
  $("feedback").className = "feedback " + kind;
  $("feedback").textContent = message;
  updateVPeek();
}

function updateVHint() {
  const el = $("v-move-hint");
  if (!el || !session) return;
  const is3d = Boolean(settings.board3d);
  const isLive = session.history.length === 1;
  const isBlind = session.mode === "blind" && session.phase === "study";
  if (isLive) {
    el.textContent = is3d
      ? "Live board — click or drag your piece."
      : "Live board — click start square, then target square.";
    return;
  }
  const base = is3d
    ? "3D: Click or drag start → end square · drag outside board to orbit."
    : "2D: Click start square, then target square.";
  el.textContent = isBlind ? `${base} Pieces hide on first click.` : base;
}

function renderVMoveTable(activeFrameIdx = null) {
  const box = $("v-seq-box");
  const container = $("v-seq-moves");
  const legend = $("v-seq-legend");
  if (!box || !container || !session) return;

  const isReview = session.phase === "review" && Array.isArray(session.review);
  const leadEnd = session.history.length - 1;
  const allFrames = isReview
    ? session.review
    : session.history.concat(session.played.slice(1));

  // Before any lead-in or played moves exist (depth=0 untouched), hide the card.
  if (allFrames.length <= 1) {
    box.hidden = true;
    container.innerHTML = "";
    if (legend) legend.hidden = true;
    return;
  }

  // Only show lead-in moves starting from current offset during play/study; show full history in review.
  const startIdx = isReview ? 0 : session.offset;
  const hasTactic = allFrames.length - 1 > leadEnd;
  if (legend) legend.hidden = !hasTactic;

  const startFen = allFrames[startIdx]?.fen || "";
  const items = allFrames.slice(startIdx + 1).map((frame, offset) => {
    const frameIdx = startIdx + 1 + offset;
    return { text: frame.label, frameIdx, isTactic: frameIdx > leadEnd };
  });
  const rows = buildNumberedMoveRows(startFen, items);

  container.innerHTML = "";
  rows.forEach((row) => {
    const div = document.createElement("div");
    div.className = "play-move-row";
    const num = document.createElement("span");
    num.className = "mv-num";
    num.textContent = `${row.num}.`;
    div.append(num);

    const makeCell = (entry, fallback) => {
      if (!entry) {
        const blank = document.createElement("span");
        blank.className = "play-move-blank";
        blank.textContent = fallback || "";
        return blank;
      }
      const cls =
        "play-move-btn " +
        (entry.isTactic ? "v-mv-tactic" : "v-mv-lead") +
        (isReview && activeFrameIdx === entry.frameIdx ? " is-active" : "");
      if (isReview) {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = cls;
        btn.textContent = entry.text;
        btn.addEventListener("click", () => board.step(entry.frameIdx));
        return btn;
      }
      const sp = document.createElement("span");
      sp.className = cls;
      sp.textContent = entry.text;
      return sp;
    };

    div.append(makeCell(row.white, "…"));
    div.append(makeCell(row.black, ""));
    container.append(div);
  });
  box.hidden = false;
}

function updateVPeek() {
  const peek = $("play-peek-text");
  if (!peek) return;
  const parts = [];
  if (session?.phase === "review") {
    parts.push($("feedback")?.textContent?.trim() || "Done");
  } else {
    parts.push(session?.mode === "blind" ? "Blindfold" : "Frozen");
    const depth = session ? session.history.length - 1 : 0;
    if (depth > 0) parts.push(`${depth} ${depth === 1 ? "ply" : "plies"}`);
  }
  const tagBtn = $("show-tag");
  if (tagBtn && !tagBtn.hidden) parts.push("Tap for tag");
  else if (!$("tag-badge")?.hidden && $("tag-badge")?.textContent) {
    parts.push($("tag-badge").textContent);
  }
  peek.textContent = parts.filter(Boolean).join(" · ") || "Visualize the move";
}

function syncVModeButtons() {
  const modeVal = $("mode")?.value || "frozen";
  document.querySelectorAll(".v-mode-btn").forEach((btn) => {
    btn.classList.toggle("is-active", btn.dataset.mode === modeVal);
  });
}

function appendMoves(container, chunks, perRow = 4) {
  chunks.forEach((chunk, i) => {
    if (chunks.length > perRow && i > 0 && i % perRow === 0) {
      const br = document.createElement("span");
      br.className = "turn-after-break";
      br.setAttribute("aria-hidden", "true");
      container.append(br);
    }
    const move = document.createElement("span");
    move.className = "turn-move";
    move.textContent = chunk;
    container.append(move);
  });
}

function banner(color, text, leadChunks = [], playedChunks = []) {
  const bar = $("turn-bar");
  const after = $("turn-after");
  const hasAfter = leadChunks.length > 0 || playedChunks.length > 0;
  bar.className = "turn-banner turn-bar turn-" + color + (hasAfter ? " has-after" : "");
  $("shape").className = "turn-shape " + (color === "w" ? "white-sq" : "black-tri");
  $("turn").textContent = text;
  if (after) {
    after.innerHTML = "";
    if (leadChunks.length) {
      const lead = document.createElement("span");
      lead.className = "turn-after-lead";
      appendMoves(lead, leadChunks);
      after.append(lead);
    }
    if (playedChunks.length) {
      const pl = document.createElement("span");
      pl.className = "turn-after-played";
      appendMoves(pl, playedChunks);
      after.append(pl);
    }
    after.hidden = !hasAfter;
  }
}

function updateTurnBanner() {
  const { history, offset, remaining, side, played } = session;
  const color = side === "w" ? "White" : "Black";
  const leadChunks = remaining > 0 ? notationMoves(history, offset) : [];
  const allFrames = history.concat(played.slice(1));
  const playedChunks = played.length > 1 ? notationMoves(allFrames, history.length - 1) : [];
  const hasAfter = leadChunks.length > 0 || playedChunks.length > 0;
  banner(side, hasAfter ? color + " to play AFTER" : color + " to play", leadChunks, playedChunks);
  renderVMoveTable();
}

function buildVisualizeAnalysisLinks() {
  if (!session?.history?.length) return null;
  const startFen = session.history[0].fen;
  const pgnGame = new Chess(startFen);
  pgnGame.setHeader("Event", "Chess Tactics");
  pgnGame.setHeader("Site", "Offline trainer");
  // Include lead-in moves up until the solving position (never including the solution).
  for (let i = 1; i < session.history.length; i++) {
    pgnGame.move(session.history[i].label);
  }
  const pgn = pgnGame.pgn();
  return {
    fen: startFen,
    lichess_position: `https://lichess.org/analysis/${startFen.replace(/ /g, "_")}`,
    lichess_pgn: `https://lichess.org/analysis/pgn/${encodeURIComponent(pgn)}`,
    chesscom: `https://www.chess.com/analysis?fen=${encodeURIComponent(startFen)}`,
  };
}

function refreshAnalysisLinks() {
  const links = buildVisualizeAnalysisLinks();
  if (!links) return;
  const lichess = $("analysis-lichess");
  const lichessPgn = $("analysis-lichess-pgn");
  const chesscom = $("analysis-chesscom");
  if (lichess) lichess.href = links.lichess_position;
  if (lichessPgn) lichessPgn.href = links.lichess_pgn;
  if (chesscom) chesscom.href = links.chesscom;
}

function puzzleDepth(item) {
  if (payload.lock_depth && Number.isInteger(item.depth)) return item.depth;
  return Number($("depth").value);
}

function updateTagUI(item, forceShow = false) {
  const label = item.track_label || item.chapter || "";
  const show = (payload.show_tags || forceShow) && label;
  $("tag-badge").textContent = label;
  $("tag-badge").hidden = !show;
  $("show-tag").hidden = !payload.can_show_tag || show || !label;
  updateVPeek();
}

async function resolveStaticPayload() {
  const params = new URLSearchParams(location.search);
  const pack = params.get("pack") || "pv_0";
  if (pack === "proto") {
    return { pack, title: "Visualize · Prototype", subtitle: "Available in local dev only.", items: [] };
  }
  const res = await fetch(appUrl("/data/visualize_v.json"));
  const bundle = await res.json();
  const trial = pack === "pv_0";
  const mode = trial ? "pv_0" : "pv_1";
  const track = trial ? params.get("track") || bundle.default_track : null;
  const set = trial ? null : Number(params.get("set")) || 1;
  const items = bundle[mode].filter(p => trial
    ? track === "all" || p.track === track
    : Number(p.set_index) === set);
  const first = items[0];
  const label = trial
    ? (track === "all" ? "All Trial Themes" : first?.track_label || track)
    : `${first?.band || ""} · Set ${first?.band_index ?? set}`;
  return {
    ...bundle.options[mode], track, set, items,
    title: `${PACK_CODES[mode]} · ${label}`,
  };
}

function populateJump() {
  const sel = $("jump");
  sel.innerHTML = deck.map((_, i) => `<option value="${i}">Puzzle ${i + 1}</option>`).join("");
}

function recordFailure(ply = 0) {
  if (!training || failed || training.recorded || training.replay) return;
  failed = true;
  training.send(
    "/api/finish",
    {
      puzzle_id: deck[index].id,
      result: "revealed",
      elapsed_ms: currentElapsed(),
      hints: assisted ? 1 : 0,
      wrong_moves: assisted ? 0 : 1,
      ply,
    },
    "failed",
  ).catch(() => {});
}

function handleSelectChange(source) {
  if (source) {
    feedback(`From ${source} → click destination square (or press Esc to cancel).`, "info");
  } else if (session?.phase === "study" || session?.phase === "solve") {
    updateFeedbackPrompt();
  }
}

function updateFeedbackPrompt() {
  if (!session) return;
  const { remaining, phase, mode } = session;
  if (phase === "study") {
    feedback(mode === "blind"
      ? "Study the board, then click to begin."
      : "Visualize the moves, then play the tactic.");
  } else {
    feedback(remaining
      ? "Find the winning move."
      : "Make the best move on the board.");
  }
  updateVHint();
}

function load(n = index) {
  flushActiveVisit();
  board?.destroy();
  index = Math.max(0, Math.min(deck.length - 1, n));
  const item = deck[index];
  const depth = puzzleDepth(item);
  failed = false;
  assisted = false;
  session = new VisualizeSession(item, { depth, mode: $("mode").value });
  board = mountVisualizeBoard({
    host: $("board"),
    promotionDialog: $("promotion"),
    session,
    settings,
    onAttempt: handleAttempt,
    onFrame: showFrame,
    onInteract: () => { if (training) startTimer(); },
    onStart: () => updateCopy(false),
    onSelectChange: handleSelectChange,
  });

  $("page-title").textContent = payload.title || "Visualize";
  if ($("v-mobile-title")) $("v-mobile-title").textContent = payload.title || "Visualize";
  $("depth").hidden = Boolean(payload.lock_depth);
  $("jump").value = index;
  $("prev").disabled = index === 0;
  $("next").disabled = index === deck.length - 1;
  $("next").hidden = false;
  $("advance").hidden = true;
  $("count").textContent = (index + 1) + " / " + deck.length;
  if ($("v-mobile-count")) $("v-mobile-count").textContent = `${index + 1}/${deck.length}`;
  $("deck-bar").style.width = ((index + 1) / deck.length) * 100 + "%";
  $("badge").textContent = depth === 0
    ? "Live"
    : `${depth} ${depth === 1 ? "ply" : "plies"}`;
  $("deck-label").textContent = payload.pack === "proto" ? "Learning examples" : "Set progress";
  $("solution").textContent = "Solution";
  syncVModeButtons();
  updateVHint();
  $("subtitle").textContent = "";
  updateTagUI(item, false);
  for (const button of document.querySelectorAll(".move-nav button")) button.disabled = true;

  if (training) {
    const savedMs = training.begin(item.id);
    $("timer").hidden = false;
    resetTimer(savedMs);
  } else {
    $("timer").hidden = true;
    resetTimer(0);
  }
  render();
}

function updateCopy(redrawBoard = true) {
  const { history, offset, remaining, side, phase } = session;
  if (redrawBoard) board.render();
  const isLive = history.length === 1;
  refreshAnalysisLinks();
  $("one").hidden = $("reveal").hidden = isLive;
  $("one").disabled = $("reveal").disabled = !remaining;
  const color = side === "w" ? "White" : "Black";
  if (phase === "study") {
    $("heading").textContent = "Visualize the moves";
    $("position").textContent = offset > 0
      ? `${remaining} ${remaining === 1 ? "ply" : "plies"} left`
      : (session.mode === "blind" ? "Study · Blindfold" : "Study · Frozen board");
    updateTurnBanner();
    updateFeedbackPrompt();
  } else {
    $("heading").textContent = "Find the tactic";
    updateTurnBanner();
    if (!remaining) $("position").textContent = isLive ? "Live board" : "Position revealed";
    else if (session.mode === "blind") $("position").textContent = "Blindfold";
    else $("position").textContent = "Frozen board";
    updateFeedbackPrompt();
  }
}

function render() {
  updateCopy(true);
}

function handleAttempt(result) {
  if (result.status === "retry") {
    recordFailure();
    return feedback("Try again.", "bad");
  }
  if (result.status === "solved") return finish(result);
  updateTurnBanner();
  feedback("Correct. Opponent played " + result.reply + ". Your move.", "ok");
}

function finish(result) {
  stopTimer();
  const puzzle = deck[index];
  if (training && result && !failed && !assisted && !training.recorded && !training.replay) {
    training.send(
      "/api/attempt",
      {
        puzzle_id: puzzle.id,
        uci: result.uci,
        ply: result.ply,
        elapsed_ms: currentElapsed(),
        hints: 0,
        wrong_moves: 0,
      },
      "solved",
    ).catch(() => {});
  }
  renderVMoveTable(session.review.length - 1);
  $("one").disabled = $("reveal").disabled = true;
  $("next").hidden = index !== deck.length - 1;
  $("advance").hidden = index === deck.length - 1;
  $("solution").textContent = "Replay";
  const heading = puzzle.track_label || puzzle.chapter;
  $("heading").textContent = payload.pack === "pv_1" ? heading : heading + " · " + puzzle.rating;
  updateTagUI(puzzle, true);
  if (result) feedback(result.assisted || failed ? "Solved with help." : "Solved!", "ok");
  else feedback("Solution revealed.", "info");
  board.replay();
}

function showFrame(n, frame) {
  const { review, history } = session;
  const color = frame.fen.split(" ")[1];
  banner(color, n < history.length - 1 ? "Game history" : "Tactic");
  $("position").textContent = n + " / " + (review.length - 1) + " · " + frame.label;
  $("first").disabled = $("back").disabled = n === 0;
  $("last").disabled = $("forward").disabled = n === review.length - 1;
  cursor = n;
  renderVMoveTable(n);
}

$("show-tag").onclick = () => updateTagUI(deck[index], true);
const howtoBtn = $("v-howto-btn");
const howtoDialog = $("v-howto-dialog");
if (howtoBtn && howtoDialog) {
  let demo = null;
  howtoBtn.onclick = () => {
    if (!demo) demo = mountVisualizeDemo($("v-play-demo"));
    else demo.reset();
    howtoDialog.showModal();
    demo?.play();
  };
  howtoDialog.addEventListener("close", () => demo?.pause());
}
const chrome = mountTrainerChrome({
  menuBtnId: "v-menu-btn",
  menuId: "v-menu",
  settingsBtnId: "v-settings-btn",
  settingsId: "v-settings-menu",
  fullscreenBtnId: "v-fullscreen-btn",
  mobileToolsId: "v-mobile-tools",
  iconToolsId: "v-icon-tools",
});

const analysisBtn = $("analysis-btn");
const analysisPanel = $("analysis-panel");
if (analysisBtn && analysisPanel) {
  analysisBtn.onclick = event => {
    event.stopPropagation();
    const open = analysisPanel.classList.contains("hidden");
    chrome.closeSettings();
    if (open) refreshAnalysisLinks();
    analysisPanel.classList.toggle("hidden", !open);
    analysisBtn.setAttribute("aria-expanded", String(open));
  };
  const copyFenBtn = $("analysis-copy-fen");
  if (copyFenBtn) {
    copyFenBtn.onclick = async () => {
      const links = buildVisualizeAnalysisLinks();
      if (!links) return;
      await copyTextWithToast(links.fen, "FEN copied.");
      chrome.closeAnalysis();
    };
  }
}
$("one").onclick = () => {
  if (training) startTimer();
  assisted = true;
  recordFailure();
  session.reveal(1);
  render();
};
$("reveal").onclick = () => {
  if (training) startTimer();
  assisted = true;
  recordFailure();
  session.reveal();
  render();
};
$("solution").onclick = () => {
  if (session.phase === "review") return board.replay();
  if (training) startTimer();
  assisted = true;
  recordFailure();
  session.showSolution();
  finish();
};
$("first").onclick = () => board.step(0);
$("back").onclick = () => board.step(cursor - 1);
$("forward").onclick = () => board.step(cursor + 1);
$("last").onclick = () => board.step(session.review.length - 1);
$("flip").onclick = () => board.flip();
bindBoard3DToggle($("toggle-3d"), settings, writeSettings, () => {
  updateVHint();
  if (session && deck.length) {
    board?.destroy();
    board = mountVisualizeBoard({
      host: $("board"),
      promotionDialog: $("promotion"),
      session,
      settings,
      onAttempt: handleAttempt,
      onFrame: showFrame,
      onInteract: () => { if (training) startTimer(); },
      onStart: () => updateCopy(false),
      onSelectChange: handleSelectChange,
    });
    if (session.phase === "review") board.step(cursor);
    else board.render(false);
  }
});
document.querySelectorAll(".v-mode-btn").forEach(btn => {
  btn.addEventListener("click", () => {
    const modeSel = $("mode");
    if (!modeSel || modeSel.value === btn.dataset.mode) return;
    modeSel.value = btn.dataset.mode;
    syncVModeButtons();
    load();
  });
});
$("mode").onchange = $("depth").onchange = $("restart").onclick = () => {
  syncVModeButtons();
  load();
};
$("jump").onchange = () => load(Number($("jump").value));
$("prev").onclick = () => load(index - 1);
$("advance").onclick = $("next").onclick = () => load(index + 1);
document.addEventListener("visibilitychange", () => {
  if (!training || !clock.isStarted() || session?.phase === "review") return;
  if (document.hidden) {
    const ms = stopTimer();
    training.checkpoint(ms).catch(() => {});
  } else {
    clock.resume();
  }
});
window.addEventListener("pagehide", () => {
  if (!training || !clock.isStarted() || session?.phase === "review") return;
  const ms = stopTimer();
  rememberExit(training.row, training.id, ms, training.saved, training.free);
  training.checkpoint(ms).catch(() => {});
});
document.addEventListener("keydown", event => {
  if (event.key === "Escape") {
    if (chrome.isDrawerOpen()) {
      chrome.setDrawer(false);
      return;
    }
    if (chrome.isFullscreen()) chrome.setFullscreen(false);
    chrome.closeMenu();
    chrome.closeSettings();
    chrome.closeAnalysis();
    board?.clearInput();
  }
  if (session?.phase !== "review" || event.target.matches("select")) return;
  if (event.key === "ArrowLeft") $("back").click();
  if (event.key === "ArrowRight") $("forward").click();
});

async function boot() {
  if (isStaticMode() || !deck.length) {
    payload = await resolveStaticPayload();
    deck = payload.items || [];
    $("examples").textContent = JSON.stringify(deck);
  }
  const backLink = $("visualize-back-link");
  if (backLink) {
    const dest = PACK_META[payload.pack]?.backUrl || "/visualize";
    const backLabels = { pv_0: "← V.0 Trial", pv_1: "← V.1 Elementary" };
    backLink.href = appUrl(dest);
    backLink.textContent = backLabels[payload.pack] || "← Visualize";
    if ($("v-back-mobile")) $("v-back-mobile").href = appUrl(dest);
  }
  if (!deck.length) {
    feedback("No visualization puzzles found for this selection.", "bad");
    return;
  }
  populateJump();
  let startIndex = 0;
  if (payload.tracked) {
    $("run-state").hidden = false;
    $("v-stats").hidden = false;
    const candidate = new Training();
    try {
      const resumeId = await candidate.open(
        { pack: payload.pack, track: payload.track, set: payload.set },
        deck,
        payload.title,
        { sets: PACK_META.pv_1.defaultSets },
        () => { stopTimer(); },
      );
      training = candidate;
      if (resumeId) {
        const idx = deck.findIndex(p => p.id === resumeId);
        if (idx >= 0) startIndex = idx;
      }
    } catch (err) {
      console.warn(err);
      training = null;
      const runState = $("run-state");
      runState.textContent = "Progress unavailable · ";
      const retry = document.createElement("button");
      retry.type = "button";
      retry.className = "btn sm";
      retry.textContent = "Retry";
      retry.onclick = () => location.reload();
      const untracked = document.createElement("button");
      untracked.type = "button";
      untracked.className = "btn sm ghost";
      untracked.textContent = "Practice untracked";
      untracked.onclick = () => {
        runState.textContent = "Untracked practice (not saved)";
        load(startIndex);
      };
      runState.append(retry, " ", untracked);
      feedback("Could not load saved progress: " + (err?.message || "unknown error") + ". Retry or choose untracked practice.", "bad");
      return;
    }
  }
  load(startIndex);
}

boot();
