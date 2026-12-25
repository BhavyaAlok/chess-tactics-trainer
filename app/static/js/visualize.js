import { apiJson, appUrl, isStaticMode } from "./backend.js";
import { readSettings } from "./settings.js";
import { VisualizeSession, notation } from "./visualize/session.js";
import { mountVisualizeBoard } from "./visualize/board.js";
import { Training } from "./training.js";

const $ = id => document.getElementById(id);
const settings = readSettings();

let payload = JSON.parse($("visualize-payload").textContent);
let deck = payload.items || [];
let board, session, index = 0, cursor = 0;
let training = null;
let failed = false, assisted = false, startedAt = 0, baseElapsed = 0, tickTimer = null;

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

function startTimer(initialMs = 0) {
  stopTimer();
  baseElapsed = initialMs;
  startedAt = document.hidden ? 0 : Date.now();
  $("timer").textContent = fmtTime(currentElapsed());
  tickTimer = setInterval(() => {
    const ms = currentElapsed();
    $("timer").textContent = fmtTime(ms);
    if (training && !training.replay && !training.recorded && session?.phase !== "review") {
      training.checkpoint(ms).catch(() => {});
    }
  }, 5000);
}

function feedback(message, kind = "info") {
  $("feedback").className = "feedback " + kind;
  $("feedback").textContent = message;
}

function banner(color, text) {
  $("turn-bar").className = "turn-banner turn-bar turn-" + color;
  $("shape").className = "turn-shape " + (color === "w" ? "white-sq" : "black-tri");
  $("turn").textContent = text;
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
      subtitle: "Unrated · Tags shown · 0–3 plies before the tactic.",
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
    subtitle: "Unrated · Shuffled ratings · 0–8 plies before the tactic.",
    show_tags: false, can_show_tag: true, lock_depth: true, tracked: true,
    items,
  };
}

function populateJump() {
  const sel = $("jump");
  sel.innerHTML = deck.map((item, i) => {
    const d = payload.lock_depth && Number.isInteger(item.depth) ? ` · ${item.depth}p` : "";
    return `<option value="${i}">Puzzle ${i + 1}${d}</option>`;
  }).join("");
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
  });

  $("page-title").textContent = payload.title || "Visualize";
  $("depth-badge").hidden = !payload.lock_depth;
  $("depth").hidden = Boolean(payload.lock_depth);
  $("depth-badge").textContent = depth === 0 ? "0 plies · Live board" : `${depth} ${depth === 1 ? "ply" : "plies"} before`;
  $("jump").value = index;
  $("prev").disabled = index === 0;
  $("next").disabled = index === deck.length - 1;
  $("advance").hidden = true;
  $("count").textContent = (index + 1) + " / " + deck.length;
  $("deck-bar").style.width = ((index + 1) / deck.length) * 100 + "%";
  $("badge").textContent = `PUZZLE ${index + 1}` + (depth === 0 ? " · LIVE" : "");
  $("deck-label").textContent = payload.pack === "proto" ? "Learning examples" : "Set progress";
  $("line").hidden = true;
  $("solution").textContent = "Solution";
  $("subtitle").textContent = payload.subtitle || (session.mode === "blind"
    ? "Study the board. The pieces disappear when you start solving."
    : "The board stays frozen while you play the tactic.");
  updateTagUI(item, false);
  for (const button of document.querySelectorAll(".move-nav button")) button.disabled = true;

  if (training) {
    const savedMs = training.begin(item.id);
    $("timer").hidden = false;
    startTimer(savedMs);
  } else {
    $("timer").hidden = true;
    stopTimer();
  }
  render();
}

function render() {
  const { history, offset, remaining, side, phase } = session;
  board.render();
  $("history").textContent = remaining === 0 && history.length === 1
    ? "0 plies — solve directly on the live board."
    : (notation(history, offset) || "All moves revealed");
  $("one").disabled = $("reveal").disabled = !remaining;
  $("start").hidden = phase === "solve";
  const color = side === "w" ? "White" : "Black";
  if (phase === "study") {
    $("heading").textContent = "Visualize the moves";
    $("position").textContent = remaining + (remaining === 1 ? " ply" : " plies") + " before the tactic";
    banner(side, color + " to solve");
    feedback("Play these moves in your head, then start solving.");
  } else {
    $("heading").textContent = "Find the tactic";
    banner(side, color + " to play");
    if (!remaining) $("position").textContent = history.length === 1 ? "Live board" : "Position revealed";
    else if (session.mode === "blind") $("position").textContent = "Blindfold";
    else $("position").textContent = "Frozen board";
    feedback(remaining
      ? "Select the origin and destination squares, even if they look empty."
      : "Make the best move on the board.");
  }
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
  showLine(session.played, "Moves played");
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
  $("history").textContent = session.history.length > 1 ? notation(session.history) : "Live start position";
  showLine(session.line, "Tactic");
  $("start").hidden = true;
  $("one").disabled = $("reveal").disabled = true;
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

$("start").onclick = () => { session.start(); render(); };
$("show-tag").onclick = () => updateTagUI(deck[index], true);
$("one").onclick = () => {
  assisted = true;
  recordFailure();
  session.reveal(1);
  render();
};
$("reveal").onclick = () => {
  assisted = true;
  recordFailure();
  session.reveal();
  render();
};
$("solution").onclick = () => {
  if (session.phase === "review") return board.replay();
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
$("mode").onchange = $("depth").onchange = $("restart").onclick = () => load();
$("jump").onchange = () => load(Number($("jump").value));
$("prev").onclick = () => load(index - 1);
$("advance").onclick = $("next").onclick = () => load(index + 1);
document.addEventListener("visibilitychange", () => {
  if (!training || session?.phase === "review") return;
  if (document.hidden) {
    const ms = currentElapsed();
    stopTimer();
    training.checkpoint(ms).catch(() => {});
  } else {
    startedAt = Date.now();
  }
});
document.addEventListener("keydown", event => {
  if (event.key === "Escape") board?.clearInput();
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
