import { Chess } from "../../vendor/chess.js";
import { buildStepFrames } from "../board_utils.js";

// Frame zero is the displayed starting position. Each later frame carries
// the SAN of the move that reached it, including the opponent's setup move.
export function notation(frames, first = 0) {
  return notationMoves(frames, first).join("  ");
}

// Groups plies into atomic full-move chunks (e.g. ["40. Rd1 Rac2", "41. f6+ Kh8"])
// so long lines wrap cleanly between moves instead of splitting a move number from SAN.
export function notationMoves(frames, first = 0) {
  const chunks = [];
  frames.slice(first + 1).forEach(({ label }, i) => {
    const fields = frames[first + i].fen.split(" ");
    if (fields[1] === "w") {
      chunks.push(fields[5] + ". " + label);
    } else if (i === 0) {
      chunks.push(fields[5] + "… " + label);
    } else {
      chunks[chunks.length - 1] += " " + label;
    }
  });
  return chunks;
}

// One exercise. No deck, DOM, scoring or persistence dependencies.
// The history ends at the tactic. The solution starts with the solver's move.
export class VisualizeSession {
  #game;
  #solution;

  constructor({ fen, moves, solution }, { depth, mode }) {
    if (!Number.isInteger(depth) || depth < 0 || depth > moves.length) {
      throw new RangeError("Depth exceeds available history or is not a non-negative integer");
    }
    if (!["blind", "frozen"].includes(mode)) throw new RangeError("Unknown board mode");
    this.mode = mode;
    this.history = buildStepFrames(fen, moves).slice(-depth - 1);
    this.#game = new Chess(this.history.at(-1).fen);
    this.#solution = solution;
    this.side = this.#game.turn();
    this.offset = 0;
    this.phase = this.remaining ? "study" : "solve";
  }

  get remaining() {
    return this.history.length - 1 - this.offset;
  }

  // null means the host should render an empty board.
  get displayFen() {
    if (!this.remaining) return this.#game.fen();
    if (this.phase === "solve" && this.mode === "blind") return null;
    return this.history[this.offset].fen;
  }

  start() {
    if (this.phase === "study") this.phase = "solve";
  }

  reveal(plies = this.remaining) {
    if (this.phase === "review" || !this.remaining) return;
    if (!Number.isInteger(plies) || plies < 1) throw new RangeError("Invalid reveal count");
    this.offset += Math.min(plies, this.remaining);
    this.phase = this.remaining ? "study" : "solve";
  }

  needsPromotion({ from, to }) {
    return this.#game.moves({ square: from, verbose: true }).some(m => m.to === to && m.promotion);
  }

  get played() {
    return buildStepFrames(this.history.at(-1).fen, this.#game.history());
  }

  attempt(move) {
    if (this.phase !== "solve") throw new Error("Start solving before entering moves");
    const game = this.#game;
    const expected = this.#solution[game.history().length];
    let played;
    try {
      played = game.move(move);
    } catch {
      return { status: "retry" };
    }
    const mate = game.isCheckmate();
    if (!mate && played.lan !== expected) {
      game.undo();
      return { status: "retry" };
    }
    const reply = this.#solution[game.history().length];
    if (mate || !reply) {
      this.#finish(this.played);
      return {
        status: "solved",
        assisted: this.offset > 0,
        uci: played.lan,
        ply: game.history().length - 1,
      };
    }
    return { status: "continue", reply: game.move(reply).san };
  }

  showSolution() {
    if (this.phase !== "review") {
      this.#finish(buildStepFrames(this.history.at(-1).fen, this.#solution));
    }
  }

  #finish(line) {
    this.phase = "review";
    this.line = line;
    this.review = this.history.concat(line.slice(1));
  }
}
