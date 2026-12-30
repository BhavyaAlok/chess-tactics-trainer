/**
 * Pure JavaScript gameplay engine shared by local FastAPI and static Pages.
 * Zero dependencies on window, fetch, DOM, SQLite, IndexedDB, or board widgets.
 */
import { Chess } from "../vendor/chess.js";
import {
  MIXED_VIEW,
  SET_PACKS,
  TRIAL_SET_SIZE,
  isPhaseV,
  isRated,
  kFactorFor,
  normalizePack,
  parseSetNo,
  showsRating,
  showsThemes,
} from "./packs.js";

export const MIN_RATING = 400;
export const MAX_RATING = 3000;

export function parseUci(uci) {
  if (typeof uci !== "string" || !/^[a-h][1-8][a-h][1-8][qrbn]?$/.test(uci)) {
    throw new Error("invalid UCI move");
  }
  return {
    from: uci.slice(0, 2),
    to: uci.slice(2, 4),
    promotion: uci[4] || undefined,
  };
}

export function orientation(fen) {
  return new Chess(fen).turn();
}

export function mateIn(themes = []) {
  const vals = [];
  for (const t of themes) {
    if (t.startsWith("mateIn")) {
      const n = Number.parseInt(t.slice(6), 10);
      if (Number.isFinite(n)) vals.push(n);
    }
  }
  return vals.length ? Math.min(...vals) : null;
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

export function publicPuzzle(puzzle, reveal = false) {
  const pack = normalizePack(puzzle.pack);
  const themes = [...(puzzle.themes || [])].sort();
  const showThemes = showsThemes(pack, reveal);
  const showRating = showsRating(pack, reveal);
  return {
    id: puzzle.id,
    pack,
    start_fen: puzzle.start_fen,
    orientation: orientation(puzzle.start_fen),
    rating: showRating ? puzzle.rating : null,
    themes: showThemes ? themes : null,
    track: showThemes ? puzzle.track ?? null : null,
    subtheme: showThemes ? puzzle.subtheme ?? null : null,
    track_index: puzzle.track_index ?? null,
    curriculum_index: puzzle.curriculum_index ?? null,
    ladder_index: puzzle.ladder_index ?? null,
    deck_index: puzzle.deck_index ?? null,
    set_index: puzzle.set_index ?? null,
    set_position: puzzle.set_position ?? null,
    solver_moves: (puzzle.solver_moves || []).length,
    mate_in: showThemes ? mateIn(themes) : null,
    game_url: showThemes || reveal ? puzzle.game_url || "" : "",
    note_before: puzzle.note_before || "",
    note_after: reveal ? puzzle.note_after || "" : "",
    source: "lichess",
  };
}

export function positionAfter(puzzle, ply) {
  if (!Number.isInteger(ply) || ply < 0 || 1 + ply > puzzle.moves.length) {
    throw new Error("ply past the end of the solution");
  }
  const chess = new Chess(puzzle.start_fen);
  for (const uci of puzzle.moves.slice(1, 1 + ply)) {
    const move = chess.move(parseUci(uci));
    if (!move) throw new Error("stored move is illegal");
  }
  return chess;
}

export function boardAt(puzzle, ply) {
  if (!Number.isInteger(ply) || ply < 0 || ply % 2 !== 0) {
    throw new Error("ply must be a non-negative even number");
  }
  return positionAfter(puzzle, ply);
}

export function validateMove(puzzle, uci, ply) {
  const chess = boardAt(puzzle, ply);
  const moves = puzzle.moves;
  const expectedUci = moves[1 + ply];
  let played;
  try {
    played = chess.move(parseUci(uci));
  } catch {
    played = null;
  }
  if (!played) {
    return { correct: false, legal: false, reason: "illegal" };
  }
  const san = played.san;
  const mate = chess.isCheckmate();
  const isExpected = uci === expectedUci;
  if (!isExpected && !mate) {
    return {
      correct: false,
      legal: true,
      reason: "wrong",
      san,
      check: chess.isCheck(),
    };
  }

  const fenAfter = chess.fen();
  const checkAfter = chess.isCheck();
  let reply = null;
  let nextPly = ply + 1;
  const solved = mate || 1 + nextPly >= moves.length;
  if (!mate && !solved) {
    const replyUci = moves[1 + nextPly];
    const replyMove = chess.move(parseUci(replyUci));
    if (!replyMove) throw new Error("stored reply is illegal");
    reply = { uci: replyUci, san: replyMove.san, fen: chess.fen() };
    nextPly += 1;
  }

  return {
    correct: true,
    legal: true,
    san,
    fen_after: fenAfter,
    reply,
    next_ply: nextPly,
    solved,
    mate,
    check: checkAfter,
    alternative: !isExpected,
  };
}

export function puzzleHint(puzzle, ply) {
  const chess = boardAt(puzzle, ply);
  const uci = puzzle.moves[1 + ply];
  const move = chess.move(parseUci(uci));
  if (!move) throw new Error("stored hint move is illegal");
  return {
    from: move.from,
    to: move.to,
    promotion: move.promotion || null,
    san: move.san,
  };
}

export function puzzleSolution(puzzle, ply) {
  const chess = boardAt(puzzle, ply);
  const out = [];
  for (const uci of puzzle.moves.slice(1 + ply)) {
    const move = chess.move(parseUci(uci));
    if (!move) throw new Error("stored solution move is illegal");
    out.push({ uci, fen: chess.fen() });
  }
  return out;
}

export function analysisLinks(puzzle, ply) {
  const chess = positionAfter(puzzle, ply);
  const fen = chess.fen();
  const pgnGame = new Chess(puzzle.start_fen);
  pgnGame.setHeader("Event", "Chess Tactics");
  pgnGame.setHeader("Site", "Offline trainer");
  for (const uci of puzzle.moves.slice(1, 1 + ply)) {
    pgnGame.move(parseUci(uci));
  }
  const pgn = pgnGame.pgn();
  return {
    ply,
    fen,
    pgn,
    lichess_position: `https://lichess.org/analysis/${fen.replace(/ /g, "_")}`,
    lichess_pgn: `https://lichess.org/analysis/pgn/${encodeURIComponent(pgn)}`,
    chesscom: `https://www.chess.com/analysis?fen=${encodeURIComponent(fen)}`,
  };
}

export function statusOf(state) {
  return state?.status || "new";
}

export function matchesFilter(state, filter = "all") {
  const status = statusOf(state);
  return filter === "all" || filter === status || (filter === "unsolved" && status !== "solved");
}

export function orderPackEntries(pack, entries, { track = null, setNo = null } = {}) {
  const norm = normalizePack(pack);
  if (SET_PACKS.has(norm)) {
    const canonical = setNo == null || setNo === "" ? 1 : parseSetNo(setNo);
    if (canonical === null) throw new RangeError("unknown set");
    return [...entries]
      .sort(
        (a, b) =>
          (a.set_index || 0) - (b.set_index || 0) ||
          (a.set_position || 0) - (b.set_position || 0),
      )
      .filter((p) => (p.set_index || 1) === canonical);
  }
  if (norm === "p2_1" && track === "all") {
    return [...entries].sort((a, b) => (a.curriculum_index || 0) - (b.curriculum_index || 0));
  }
  if ((norm === "p2_1" || norm === "pv_0") && track && track !== "all") {
    return entries
      .filter((p) => p.track === track)
      .sort((a, b) => (a.track_index || 0) - (b.track_index || 0));
  }
  return [...entries];
}

export function selectMistakeStates(states, { catalogPuzzles, pack = null, track = null } = {}) {
  const normPack = pack ? normalizePack(pack) : null;
  return states
    .filter(
      (s) =>
        (!catalogPuzzles || Object.hasOwn(catalogPuzzles, s.puzzle_id)) &&
        s.times_failed > 0 &&
        s.recovery_count < 2 &&
        (!normPack ? !isPhaseV(s.pack) : s.pack === normPack) &&
        (!track || (catalogPuzzles ? catalogPuzzles[s.puzzle_id][1] : s.track) === track),
    )
    .sort(
      (a, b) =>
        b.times_failed - a.times_failed ||
        String(b.last_played_at).localeCompare(String(a.last_played_at)),
    );
}

export function projectDeckItem(entry, index, state, visiblePack = MIXED_VIEW) {
  const showThemes = showsThemes(visiblePack);
  return {
    id: entry.id,
    index,
    rating: showsRating(visiblePack) ? entry.rating : null,
    track: showThemes ? entry.track || null : null,
    subtheme: showThemes ? entry.subtheme || null : null,
    themes: showThemes ? [...(entry.themes || [])].sort() : null,
    set_index: entry.set_index ?? null,
    set_position: entry.set_position ?? null,
    state: statusOf(state),
  };
}

export function drawTrialSample(pool, existing = [], size = TRIAL_SET_SIZE, rng = Math.random) {
  const selected = new Set(existing.filter((id) => pool.includes(id)));
  const remaining = pool.filter((id) => !selected.has(id));
  while (selected.size < size && remaining.length) {
    const i = Math.floor(rng() * remaining.length);
    selected.add(remaining.splice(i, 1)[0]);
  }
  if (selected.size !== size) throw new Error(`This trial needs ${size} available puzzles.`);
  return [...selected];
}

export function expectedScore(user, puzzle) {
  return 1.0 / (1.0 + 10.0 ** ((puzzle - user) / 400.0));
}

export function ratingChange(before, puzzleRating, pack, clean) {
  const rated = isRated(normalizePack(pack));
  const delta = rated ? Math.round(kFactorFor(normalizePack(pack)) * (Number(clean) - expectedScore(before, puzzleRating))) : 0;
  return {
    delta,
    after: Math.max(MIN_RATING, Math.min(MAX_RATING, before + delta)),
  };
}

export function nextPuzzleState(old, puzzle, { clean, elapsed, now }) {
  const failures = old?.times_failed || 0;
  const status = clean ? "solved" : "failed";
  return {
    puzzle_id: puzzle.id,
    pack: normalizePack(puzzle.pack),
    track: puzzle.track ?? null,
    status,
    first_result: old ? old.first_result : status,
    first_time_ms: old ? old.first_time_ms : elapsed,
    latest_time_ms: elapsed,
    last_played_at: now,
    last_solved_at: clean ? now : old?.last_solved_at ?? null,
    times_failed: failures + Number(!clean),
    recovery_count: clean && failures ? Math.min(2, old.recovery_count + 1) : 0,
  };
}
