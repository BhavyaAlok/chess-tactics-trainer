import { Chess } from "../vendor/chess.js";
import { apiJson, appUrl, isStaticMode } from "./backend.js";
import { readSettings, writeSettings } from "./settings.js";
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
let failed = false, assisted = false, startedAt = 0, baseElapsed = 0, tickTimer = null, timerStarted = false;

const fmtTime = ms => {
  const s = Math.max(0, Math.floor(ms / 1000));
  return Math.floor(s / 60) + ":" + String(s % 60).padStart(2, "0");
};

function currentElapsed() {
  if (!startedAt) return baseElapsed;
  return baseElapsed + (document.hidden ? 0 : Math.max(0, Date.now() - startedAt));
}

function stopTimer() {
  baseElapsed = currentElapsed();
  startedAt = 0;
  clearInterval(tickTimer);
  tickTimer = null;
}

function resetTimer(initialMs = 0) {
  stopTimer();
  timerStarted = false;
  baseElapsed = initialMs;
  $("timer").textContent = fmtTime(initialMs);
}

function startTimer(initialMs = baseElapsed) {
  if (timerStarted) return;
  stopTimer();
  timerStarted = true;
  baseElapsed = initialMs;
  startedAt = document.hidden ? 0 : Date.now();
  $("timer").textContent = fmtTime(currentElapsed());
  let ticks = 0;
  tickTimer = setInterval(() => {
    const ms = currentElapsed();
    $("timer").textContent = fmtTime(ms);
    ticks += 1;
    if (ticks % 5 === 0 && training && !training.replay && !training.recorded && session?.phase !== "review") {
      training.checkpoint(ms).catch(() => {});
    }
  }, 1000);
}

function feedback(message, kind = "info") {
  $("feedback").className = "feedback " + kind;
  $("feedback").textContent = message;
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
}

async function resolveStaticPayload() {
  const params = new URLSearchParams(location.search);
  const pack = params.get("pack") || "pv_0";
  const track = params.get("track");
  const setNo = params.get("set") ? Number(params.get("set")) : null;
  const res = await fetch(appUrl("/data/visualize_v.json"));
  const bundle = await res.json();
  if (pack === "proto") {
    return {
      pack: "proto", track: null, set: null,
      title: "Visualize · Prototype",
      subtitle: "Available in local dev only.",
      show_tags: false, can_show_tag: false, lock_depth: false, tracked: false,
      items: [],
    };
  }
  if (pack === "pv_0") {
    const selected = track || "mate_in_1";
    const items = selected === "all"
      ? (bundle.pv_0 || [])
      : (bundle.pv_0 || []).filter(p => p.track === selected);
    const title = selected === "all"
      ? "V.0 · All Trial Themes"
      : "V.0 · " + (items[0]?.track_label || selected);
    return {
      pack: "pv_0", track: selected, set: null,
      title,
      subtitle: "How to play: click the piece's square, then its destination square (no helper dots). Repeat until solved.",
      show_tags: true, can_show_tag: false, lock_depth: true, tracked: true,
      items,
    };
  }
  const num = setNo || 1;
  const items = (bundle.pv_1 || []).filter(p => Number(p.set_index) === num);
  const band = items[0]?.band || "";
  return {
    pack: "pv_1", track: null, set: num,
    title: `V.1 · ${band} · Set ${items[0] ? ((num - 1) % 4) + 1 : num}`,
    subtitle: "Unrated · Visualize the moves in your head, then play the winning move.",
    show_tags: false, can_show_tag: true, lock_depth: true, tracked: true,
    items,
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
      ? "Study the board. First click or drag hides pieces."
      : "Visualize the moves, then click or drag start → end.");
  } else {
    feedback(remaining
      ? "Select or drag start → end square (even if it looks empty)."
      : "Make the best move on the board.");
  }
}

function load(n = index) {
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
  $("depth").hidden = Boolean(payload.lock_depth);
  $("jump").value = index;
  $("prev").disabled = index === 0;
  $("next").disabled = index === deck.length - 1;
  $("next").hidden = false;
  $("advance").hidden = true;
  $("count").textContent = (index + 1) + " / " + deck.length;
  $("deck-bar").style.width = ((index + 1) / deck.length) * 100 + "%";
  $("badge").textContent = depth === 0
    ? `PUZZLE ${index + 1} · LIVE`
    : `PUZZLE ${index + 1} · ${depth} ${depth === 1 ? "PLY" : "PLIES"}`;
  $("deck-label").textContent = payload.pack === "proto" ? "Learning examples" : "Set progress";
  $("line").hidden = true;
  $("solution").textContent = "Solution";
  const calloutSub = $("v-move-callout-sub");
  if (calloutSub) {
    calloutSub.textContent = depth === 0
      ? "Live board — click or drag your piece to its target square."
      : session.mode === "blind"
        ? "Pieces hide on your first click · Drag outside board to orbit (3D)."
        : "Even on empty squares · Drag outside board to orbit (3D).";
  }
  const callout = $("v-move-callout");
  if (callout) callout.hidden = false;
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
  $("history-box").hidden = true;
  if (!isLive) {
    $("history").textContent = notation(history, offset) || "All moves revealed";
  }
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

function showLine(frames, label) {
  $("line").hidden = false;
  $("line-label").textContent = label;
  $("played").textContent = notation(frames);
}

function handleAttempt(result) {
  if (result.status === "retry") {
    recordFailure();
    return feedback("Try again.", "bad");
  }
  if (result.status === "solved") return finish(result);
  updateTurnBanner();
  $("played").textContent = notation(session.played);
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
  const callout = $("v-move-callout");
  if (callout) callout.hidden = true;
  if (session.history.length > 1) {
    $("history-box").hidden = false;
    $("history").textContent = notation(session.history);
  }
  showLine(session.line, "Tactic");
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
const analysisBtn = $("analysis-btn");
const analysisPanel = $("analysis-panel");
if (analysisBtn && analysisPanel) {
  const closeAnalysis = () => {
    analysisPanel.classList.add("hidden");
    analysisBtn.setAttribute("aria-expanded", "false");
  };
  analysisBtn.onclick = event => {
    event.stopPropagation();
    const open = analysisPanel.classList.contains("hidden");
    if (open) refreshAnalysisLinks();
    analysisPanel.classList.toggle("hidden", !open);
    analysisBtn.setAttribute("aria-expanded", String(open));
  };
  document.addEventListener("click", event => {
    if (!event.target.closest(".analysis")) closeAnalysis();
  });
  const copyFenBtn = $("analysis-copy-fen");
  if (copyFenBtn) {
    copyFenBtn.onclick = async () => {
      const links = buildVisualizeAnalysisLinks();
      if (!links) return;
      try {
        await navigator.clipboard.writeText(links.fen);
        window.toast("FEN copied.");
      } catch {
        window.toast(links.fen);
      }
      closeAnalysis();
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
const toggle3dBtn = $("toggle-3d");
function sync3dButton() {
  if (!toggle3dBtn) return;
  const on = Boolean(settings.board3d);
  toggle3dBtn.setAttribute("aria-pressed", String(on));
  toggle3dBtn.classList.toggle("primary", on);
  toggle3dBtn.textContent = on ? "2D board" : "3D board";
}
if (toggle3dBtn) {
  sync3dButton();
  toggle3dBtn.onclick = () => {
    settings.board3d = !settings.board3d;
    writeSettings(settings);
    sync3dButton();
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
  };
}
$("mode").onchange = $("depth").onchange = $("restart").onclick = () => load();
$("jump").onchange = () => load(Number($("jump").value));
$("prev").onclick = () => load(index - 1);
$("advance").onclick = $("next").onclick = () => load(index + 1);
document.addEventListener("visibilitychange", () => {
  if (!training || !timerStarted || session?.phase === "review") return;
  if (document.hidden) {
    const ms = currentElapsed();
    stopTimer();
    training.checkpoint(ms).catch(() => {});
  } else {
    startedAt = Date.now();
  }
});
function closeVMenu() {
  $("v-menu")?.classList.add("hidden");
  $("v-menu-btn")?.setAttribute("aria-expanded", "false");
}

function closeVSettings() {
  $("v-settings-menu")?.classList.add("hidden");
  $("v-settings-btn")?.setAttribute("aria-expanded", "false");
}

function setVFullscreen(on) {
  document.body.classList.toggle("play-fullscreen", on);
  const btn = $("v-fullscreen-btn");
  if (btn) {
    btn.setAttribute("aria-pressed", String(on));
    btn.setAttribute("aria-label", on ? "Exit full screen" : "Full screen");
    btn.title = on ? "Exit full screen (Esc)" : "Full screen";
    btn.classList.toggle("is-active", on);
  }
}

$("v-menu-btn")?.addEventListener("click", event => {
  event.stopPropagation();
  const menu = $("v-menu");
  const open = menu.classList.contains("hidden");
  closeVSettings();
  menu.classList.toggle("hidden", !open);
  $("v-menu-btn").setAttribute("aria-expanded", String(open));
});
$("v-settings-btn")?.addEventListener("click", event => {
  event.stopPropagation();
  const menu = $("v-settings-menu");
  const open = menu.classList.contains("hidden");
  closeVMenu();
  menu.classList.toggle("hidden", !open);
  $("v-settings-btn").setAttribute("aria-expanded", String(open));
});
$("v-fullscreen-btn")?.addEventListener("click", () => {
  setVFullscreen(!document.body.classList.contains("play-fullscreen"));
});
document.addEventListener("click", event => {
  const menu = $("v-menu");
  if (menu && !menu.classList.contains("hidden") && !menu.contains(event.target) && !$("v-menu-btn")?.contains(event.target)) {
    closeVMenu();
  }
  const sMenu = $("v-settings-menu");
  if (sMenu && !sMenu.classList.contains("hidden") && !sMenu.contains(event.target) && !$("v-settings-btn")?.contains(event.target)) {
    closeVSettings();
  }
});
document.addEventListener("keydown", event => {
  if (event.key === "Escape") {
    if (document.body.classList.contains("play-fullscreen")) setVFullscreen(false);
    closeVMenu();
    closeVSettings();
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
    if (payload.pack === "pv_0") {
      backLink.href = appUrl("/visualize/0");
      backLink.textContent = "← V.0 Trial";
    } else if (payload.pack === "pv_1") {
      backLink.href = appUrl("/visualize/1");
      backLink.textContent = "← V.1 Elementary";
    } else {
      backLink.href = appUrl("/visualize");
      backLink.textContent = "← Visualize";
    }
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
    training = new Training();
    const resumeId = await training.open(
      { pack: payload.pack, track: payload.track, set: payload.set },
      deck,
      payload.title,
      { sets: 36 },
      () => { stopTimer(); },
    ).catch(err => {
      console.warn(err);
      training = null;
      return null;
    });
    if (resumeId) {
      const idx = deck.findIndex(p => p.id === resumeId);
      if (idx >= 0) startIndex = idx;
    }
  }
  load(startIndex);
}

boot();
