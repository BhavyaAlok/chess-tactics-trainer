import { readSettings } from "./settings.js";
import { VisualizeSession, notation } from "./visualize/session.js";
import { mountVisualizeBoard } from "./visualize/board.js";

const $ = id => document.getElementById(id);
const deck = JSON.parse($("examples").textContent);
const settings = readSettings();
let board, session, index, cursor;

function feedback(message, kind = "info") {
  $("feedback").className = "feedback " + kind;
  $("feedback").textContent = message;
}

function banner(color, text) {
  $("turn-bar").className = "turn-banner turn-bar turn-" + color;
  $("shape").className = "turn-shape " + (color === "w" ? "white-sq" : "black-tri");
  $("turn").textContent = text;
}

function load(n = index) {
  board?.destroy();
  index = n;
  session = new VisualizeSession(deck[index], {
    depth: Number($("depth").value),
    mode: $("mode").value,
  });
  board = mountVisualizeBoard({
    host: $("board"), promotionDialog: $("promotion"), session, settings,
    onAttempt: handleAttempt, onFrame: showFrame,
  });
  $("jump").value = index;
  $("prev").disabled = index === 0;
  $("next").disabled = index === deck.length - 1;
  $("advance").hidden = true;
  $("count").textContent = (index + 1) + " / " + deck.length;
  $("deck-bar").style.width = (index + 1) / deck.length * 100 + "%";
  $("badge").textContent = "EXAMPLE " + (index + 1);
  $("line").hidden = true;
  $("solution").textContent = "Solution";
  $("subtitle").textContent = session.mode === "blind"
    ? "Study the board. The pieces disappear when you start solving."
    : "The board stays frozen while you play the tactic.";
  for (const button of document.querySelectorAll(".move-nav button")) button.disabled = true;
  render();
}

function render() {
  const { history, offset, remaining, side, phase } = session;
  board.render();
  $("history").textContent = notation(history, offset) || "All moves revealed";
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
    if (!remaining) $("position").textContent = "Position revealed";
    else if (session.mode === "blind") $("position").textContent = "Blindfold";
    feedback("Select the origin and destination squares, even if they look empty.");
  }
}

function showLine(frames, label) {
  $("line").hidden = false;
  $("line-label").textContent = label;
  $("played").textContent = notation(frames);
}

function handleAttempt(result) {
  if (result.status === "retry") return feedback("Try again.", "bad");
  if (result.status === "solved") return finish(result);
  showLine(session.played, "Moves played");
  feedback("Correct. Opponent played " + result.reply + ". Your move.", "ok");
}

function finish(result) {
  const puzzle = deck[index];
  $("history").textContent = notation(session.history);
  showLine(session.line, "Tactic");
  $("start").hidden = true;
  $("one").disabled = $("reveal").disabled = true;
  $("advance").hidden = index === deck.length - 1;
  $("solution").textContent = "Replay";
  $("heading").textContent = puzzle.chapter + " · " + puzzle.rating;
  if (result) feedback(result.assisted ? "Solved with help." : "Solved!", "ok");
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
$("one").onclick = () => { session.reveal(1); render(); };
$("reveal").onclick = () => { session.reveal(); render(); };
$("solution").onclick = () => {
  if (session.phase === "review") return board.replay();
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
document.addEventListener("keydown", event => {
  if (event.key === "Escape") board.clearInput();
  if (session.phase !== "review" || event.target.matches("select")) return;
  if (event.key === "ArrowLeft") $("back").click();
  if (event.key === "ArrowRight") $("forward").click();
});
load(0);
