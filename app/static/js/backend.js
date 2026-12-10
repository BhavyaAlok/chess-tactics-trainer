/**
 * Dual-mode backend adapter: talks to FastAPI in dev mode, or executes the
 * same puzzle rules, Elo/Leitner progression, and JSON import/export cleanly
 * in the browser for static GitHub Pages builds.
 */
import { Chess } from "../vendor/chess.js";

const STORAGE_KEY = "ctp.progress.v1";
const BOX_DAYS = { 0: 0, 1: 1, 2: 3, 3: 7, 4: 14, 5: 30, 6: 60 };
const K_FACTOR = 24;
const K_FACTOR_P2 = 2;
const START_RATING = 1500;
const LEGACY_PACK_MAP = {
  p0_tagged: "p1_tagged",
  p0_mixed: "p1_mixed",
  p0_learn: "p1_learn",
  p1: "p2_1",
  p2: "p3_2",
  p3: "p3_3",
};
const TITLES = {
  p1_tagged: "Tagged check",
  p1_mixed: "Untagged test",
  pre: "Pre-alignment",
  p2_1: "Thematic Practice",
  p3_1: "Daily Mixed Sets",
  p3_2: "Mixed Ladder",
  p3_3: "Final Practice Test",
};
const SET_PACKS = new Set(["pre", "p3_1", "p3_2", "p3_3"]);
const ALL_PACKS = ["pre", "p2_1", "p1_tagged", "p1_mixed", "p3_1", "p3_2", "p3_3"];

function normalizePack(pack) {
  if (!pack) return pack;
  return LEGACY_PACK_MAP[pack] || pack;
}
const TABLES = [
  "puzzle_state",
  "attempts",
  "sessions",
  "rating_history",
  "meta",
  "phase0_learn_progress",
];

let metaPromise = null;
let phase0Promise = null;
const packPromises = new Map();
const puzzleCache = new Map();

export function basePath() {
  return String(window.CTP?.basePath || "").replace(/\/+$/, "");
}

export function isStaticMode() {
  return Boolean(window.CTP?.staticMode);
}

export function setLabel(pack, number) {
  return (pack === "p3_2" || pack === "p3_3") && Number(number) === 1
    ? "Starter Set"
    : `Set ${number}`;
}

export function appUrl(path) {
  const clean = path.startsWith("/") ? path : `/${path}`;
  return `${basePath()}${clean}`;
}

function nowIso(offsetDays = 0) {
  const d = new Date(Date.now() + offsetDays * 86400 * 1000);
  return d.toISOString().replace(/\.\d{3}Z$/, "+00:00");
}

function emptyStore() {
  return {
    version: 1,
    exported_at: nowIso(),
    tables: {
      puzzle_state: [],
      attempts: [],
      sessions: [],
      rating_history: [],
      meta: [],
      phase0_learn_progress: [],
    },
  };
}

function readStore() {
  try {
    const raw = JSON.parse(localStorage.getItem(STORAGE_KEY) || "null");
    if (!raw || typeof raw !== "object" || typeof raw.tables !== "object") {
      return emptyStore();
    }
    const base = emptyStore();
    for (const t of TABLES) {
      if (Array.isArray(raw.tables[t])) base.tables[t] = raw.tables[t];
    }
    for (const t of ["puzzle_state", "attempts", "sessions"]) {
      for (const row of base.tables[t]) {
        if (row && row.pack) row.pack = normalizePack(row.pack);
      }
    }
    return base;
  } catch {
    return emptyStore();
  }
}

function writeStore(data) {
  data.exported_at = nowIso();
  localStorage.setItem(STORAGE_KEY, JSON.stringify(data));
}

function getUserRating(data) {
  const row = data.tables.meta.find((r) => r.key === "user_rating");
  const parsed = row ? Number.parseInt(row.value, 10) : NaN;
  return Number.isFinite(parsed) ? parsed : START_RATING;
}

function setUserRating(data, rating) {
  const row = data.tables.meta.find((r) => r.key === "user_rating");
  if (row) {
    row.value = String(rating);
  } else {
    data.tables.meta.push({ key: "user_rating", value: String(rating) });
  }
}

function expectedScore(user, puzzle) {
  return 1.0 / (1.0 + 10.0 ** ((puzzle - user) / 400.0));
}

function mateIn(themes = []) {
  const vals = [];
  for (const t of themes) {
    if (t.startsWith("mateIn")) {
      const n = Number.parseInt(t.slice(6), 10);
      if (Number.isFinite(n)) vals.push(n);
    }
  }
  return vals.length ? Math.min(...vals) : null;
}

function parseUci(uci) {
  if (!uci || uci.length < 4) throw new Error("invalid UCI move");
  return {
    from: uci.slice(0, 2),
    to: uci.slice(2, 4),
    promotion: uci[4] || undefined,
  };
}

async function fetchStaticJson(relPath) {
  const res = await fetch(appUrl(relPath));
  if (!res.ok) throw new Error(`Failed to load ${relPath}`);
  return res.json();
}

export async function loadStaticMeta() {
  if (!metaPromise) metaPromise = fetchStaticJson("/data/meta.json");
  return metaPromise;
}

async function loadStaticPack(pack) {
  if (!packPromises.has(pack)) {
    packPromises.set(pack, fetchStaticJson(`/data/packs/${pack}.json`));
  }
  return packPromises.get(pack);
}

async function loadPhase1Chapters() {
  if (!phase0Promise) {
    phase0Promise = fetchStaticJson("/data/phase1_chapters.json");
  }
  return phase0Promise;
}

async function findPuzzle(puzzleId) {
  if (puzzleCache.has(puzzleId)) return puzzleCache.get(puzzleId);
  const store = readStore();
  const state = store.tables.puzzle_state.find((s) => s.puzzle_id === puzzleId);
  const candidates = state?.pack
    ? [normalizePack(state.pack), ...ALL_PACKS]
    : ALL_PACKS;
  const tried = new Set();
  for (const pack of candidates) {
    if (tried.has(pack)) continue;
    tried.add(pack);
    try {
      const data = await loadStaticPack(pack);
      const found = (data.entries || []).find((p) => p.id === puzzleId);
      if (found) {
        puzzleCache.set(puzzleId, found);
        return found;
      }
    } catch {
      // Optional pack not built into static bundle
    }
  }
  return null;
}

async function findPhase1Example(exampleId) {
  const chapters = await loadPhase1Chapters();
  for (const ch of Object.values(chapters)) {
    const found = (ch.examples || []).find((ex) => ex.id === exampleId);
    if (found) return { ...found, track: ch.track };
  }
  return null;
}

// Packs whose rating and tags stay hidden until the puzzle has been tried.
const REVEAL_WHEN_TRIED = new Set(["pre"]);
const RATING_HIDDEN = new Set(["p3_3", "p1_mixed", "pre"]);

function publicPuzzle(puzzle, reveal = false) {
  const pack = normalizePack(puzzle.pack);
  const themes = [...(puzzle.themes || [])].sort();
  const showThemes = pack === "p2_1" || pack === "p1_tagged" || reveal;
  const showRating = !RATING_HIDDEN.has(pack) || reveal;
  const chess = new Chess(puzzle.start_fen);
  return {
    id: puzzle.id,
    pack,
    start_fen: puzzle.start_fen,
    orientation: chess.turn(),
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
    pre_index: puzzle.pre_index ?? null,
    solver_moves: (puzzle.solver_moves || []).length,
    mate_in: showThemes ? mateIn(themes) : null,
    game_url: showThemes || reveal ? puzzle.game_url || "" : "",
    note_before: puzzle.note_before || "",
    note_after: reveal ? puzzle.note_after || "" : "",
    source: "lichess",
  };
}

function positionAfter(puzzle, ply) {
  if (ply < 0 || 1 + ply > puzzle.moves.length) {
    throw new Error("ply past the end of the solution");
  }
  const chess = new Chess(puzzle.start_fen);
  for (const uci of puzzle.moves.slice(1, 1 + ply)) {
    const move = chess.move(parseUci(uci));
    if (!move) throw new Error("stored move is illegal");
  }
  return chess;
}

function boardAt(puzzle, ply) {
  if (ply < 0 || ply % 2 !== 0) {
    throw new Error("ply must be a non-negative even number");
  }
  return positionAfter(puzzle, ply);
}

function validateMove(puzzle, uci, ply) {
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

function puzzleHint(puzzle, ply) {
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

function puzzleSolution(puzzle, ply) {
  const chess = boardAt(puzzle, ply);
  const out = [];
  for (const uci of puzzle.moves.slice(1 + ply)) {
    const move = chess.move(parseUci(uci));
    if (!move) throw new Error("stored solution move is illegal");
    out.push({ uci, fen: chess.fen() });
  }
  return out;
}

function analysisLinks(puzzle, ply) {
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

function recordCompletion({
  puzzleId,
  pack,
  track,
  result,
  firstTry,
  elapsedMs,
  hints,
  wrongMoves,
  ply,
  puzzleRating,
}) {
  const cleanSolve = result === "solved" && firstTry;
  const storedResult = result === "solved" && !firstTry ? "missed" : result;
  const solved = cleanSolve;
  const revealed = storedResult === "revealed";
  const created = nowIso();

  const data = readStore();
  const idx = data.tables.puzzle_state.findIndex((r) => r.puzzle_id === puzzleId);
  const old = idx >= 0 ? data.tables.puzzle_state[idx] : null;

  const attempts = (old?.attempts || 0) + 1;
  const wrong = (old?.wrong || 0) + (cleanSolve ? 0 : 1);
  const totalWrongMoves = (old?.wrong_moves || 0) + Math.max(0, wrongMoves);
  const totalHints = (old?.hints || 0) + Math.max(0, hints);
  const totalTime = (old?.total_time_ms || 0) + Math.max(0, elapsedMs);
  const wasSolved = Boolean(old?.solved);

  let box;
  let streak;
  let due;
  if (cleanSolve) {
    box = Math.min((old?.box || 0) + 1, 6);
    streak = (old?.streak || 0) + 1;
    due = nowIso(BOX_DAYS[box] ?? 1);
  } else {
    box = 1;
    streak = 0;
    due = created;
  }

  let bestTime = old?.best_time_ms ?? null;
  if (cleanSolve && elapsedMs > 0) {
    bestTime = bestTime == null ? elapsedMs : Math.min(bestTime, elapsedMs);
  }

  const newState = {
    puzzle_id: puzzleId,
    pack,
    track: track ?? null,
    rating: puzzleRating,
    box,
    due_at: due,
    attempts,
    solved: solved || wasSolved ? 1 : 0,
    first_try: old?.first_try || (cleanSolve ? 1 : 0),
    wrong: solved ? 0 : wrong,
    revealed: revealed && !wasSolved ? 1 : old?.revealed || 0,
    wrong_moves: totalWrongMoves,
    hints: totalHints,
    streak,
    best_time_ms: bestTime,
    total_time_ms: totalTime,
    last_seen_at: created,
    solved_at: cleanSolve && !old?.solved_at ? created : old?.solved_at || null,
  };
  if (idx >= 0) {
    data.tables.puzzle_state[idx] = newState;
  } else {
    data.tables.puzzle_state.push(newState);
  }

  data.tables.attempts.push({
    id: data.tables.attempts.length + 1,
    puzzle_id: puzzleId,
    pack,
    track: track ?? null,
    result: storedResult,
    first_try: firstTry ? 1 : 0,
    elapsed_ms: elapsedMs,
    hints,
    wrong_moves: wrongMoves,
    ply,
    created_at: created,
  });

  const ratingBefore = getUserRating(data);
  let ratingAfter = ratingBefore;
  let delta = 0;
  if ((!old || old.attempts === 0) && !pack.startsWith("p1_")) {
    let score = null;
    if (cleanSolve) score = 1.0;
    else if (storedResult !== "skipped") score = 0.0;
    if (score !== null) {
      const k = pack === "p2_1" ? K_FACTOR_P2 : K_FACTOR;
      delta = Math.round(k * (score - expectedScore(ratingBefore, puzzleRating)));
      ratingAfter = Math.max(400, Math.min(3000, ratingBefore + delta));
      setUserRating(data, ratingAfter);
      data.tables.rating_history.push({
        id: data.tables.rating_history.length + 1,
        created_at: created,
        rating: ratingAfter,
        delta,
        puzzle_id: puzzleId,
        puzzle_rating: puzzleRating,
      });
    }
  }

  writeStore(data);
  window.CTP.rating = ratingAfter;
  const ratingChip = document.getElementById("sidebar-rating-value");
  if (ratingChip) ratingChip.textContent = String(ratingAfter);

  return {
    state: newState,
    rating_before: ratingBefore,
    rating_after: ratingAfter,
    delta,
  };
}

function markPhase1Example(chapterKey, exampleId) {
  const data = readStore();
  const exists = data.tables.phase0_learn_progress.some(
    (r) => r.chapter_key === chapterKey && r.example_id === exampleId,
  );
  if (!exists) {
    data.tables.phase0_learn_progress.push({
      chapter_key: chapterKey,
      example_id: exampleId,
      completed_at: nowIso(),
    });
    writeStore(data);
  }
}

export function clientRating() {
  return getUserRating(readStore());
}

export function clientPhase1CompletedIds(track) {
  const data = readStore();
  return new Set(
    data.tables.phase0_learn_progress
      .filter((r) => r.chapter_key === track)
      .map((r) => r.example_id),
  );
}

export function clientPhase1Summary(meta) {
  const data = readStore();
  const activeExamples = Array.isArray(meta?.active_example_ids)
    ? new Set(meta.active_example_ids)
    : null;
  const activeIds = Array.isArray(meta?.active_ids) ? new Set(meta.active_ids) : null;

  const completedByChapter = {};
  let learnCompleted = 0;
  for (const r of data.tables.phase0_learn_progress) {
    if (activeExamples && !activeExamples.has(r.example_id)) continue;
    if (!completedByChapter[r.chapter_key]) completedByChapter[r.chapter_key] = new Set();
    if (!completedByChapter[r.chapter_key].has(r.example_id)) {
      completedByChapter[r.chapter_key].add(r.example_id);
      learnCompleted += 1;
    }
  }
  const perPack = {};
  for (const [pack, total] of Object.entries(meta.phase1_totals || {})) {
    const rows = data.tables.puzzle_state.filter(
      (s) => s.pack === pack && (!activeIds || activeIds.has(s.puzzle_id)),
    );
    perPack[pack] = {
      total,
      attempted: rows.length,
      solved: rows.filter((s) => s.solved).length,
      mistakes: rows.filter((s) => s.wrong && !s.solved).length,
    };
  }
  return { learn_completed: learnCompleted, completed_by_chapter: completedByChapter, per_pack: perPack };
}

export function clientDashboard(meta) {
  const data = readStore();
  const allStates = data.tables.puzzle_state;
  const activeIds = Array.isArray(meta?.active_ids) ? new Set(meta.active_ids) : null;
  const states = activeIds
    ? allStates.filter((s) => activeIds.has(s.puzzle_id))
    : allStates;
  const packTotals = meta.pack_totals || {};
  const perPack = {};
  for (const [key, total] of Object.entries(packTotals)) {
    const rows = states.filter((s) => s.pack === key);
    perPack[key] = {
      total,
      attempted: rows.length,
      solved: rows.filter((s) => s.solved).length,
      first_try: rows.filter((s) => s.first_try).length,
      mistakes: rows.filter((s) => s.wrong && !s.solved).length,
      revealed: rows.filter((s) => s.revealed && !s.solved).length,
    };
  }
  const perTrack = {};
  for (const s of states) {
    if (s.pack !== "p2_1" || !s.track) continue;
    if (!perTrack[s.track]) {
      perTrack[s.track] = { attempted: 0, solved: 0, mistakes: 0 };
    }
    perTrack[s.track].attempted += 1;
    perTrack[s.track].solved += s.solved ? 1 : 0;
    perTrack[s.track].mistakes += s.wrong && !s.solved ? 1 : 0;
  }
  const now = nowIso();
  const solvedTotal = states.filter((s) => s.solved).length;
  const mistakesTotal = states.filter((s) => s.wrong && !s.solved).length;
  const dueTotal = states.filter((s) => s.due_at && s.due_at <= now).length;
  const mastered = states.filter((s) => s.solved && s.box >= 4).length;
  const attemptsTotal = data.tables.attempts.length;
  const attemptsSolved = data.tables.attempts.filter((a) => a.result === "solved").length;
  const firstTryCount = states.filter((s) => s.first_try).length;
  const totalTimeMs = allStates.reduce((acc, s) => acc + (s.total_time_ms || 0), 0);

  return {
    rating: getUserRating(data),
    per_pack: perPack,
    per_track: perTrack,
    solved: solvedTotal,
    attempted: states.length,
    mistakes: mistakesTotal,
    due: dueTotal,
    mastered,
    attempts: attemptsTotal,
    accuracy: attemptsTotal ? attemptsSolved / attemptsTotal : null,
    first_try_rate: states.length ? firstTryCount / states.length : null,
    total_time_ms: totalTimeMs,
    rating_history: [...data.tables.rating_history].sort((a, b) => a.id - b.id),
    sessions: [...data.tables.sessions].sort((a, b) => b.id - a.id).slice(0, 10),
    recent: [...data.tables.attempts].sort((a, b) => b.id - a.id).slice(0, 20),
  };
}

export async function clientPackSets(pack) {
  const packData = await loadStaticPack(pack);
  const data = readStore();
  const states = new Map(data.tables.puzzle_state.map((s) => [s.puzzle_id, s]));
  const groups = new Map();
  for (const entry of packData.entries || []) {
    const setIndex = entry.set_index || 1;
    let group = groups.get(setIndex);
    if (!group) {
      group = {
        set_index: setIndex,
        number: setIndex,
        count: 0,
        solved: 0,
        attempted: 0,
        mistakes: 0,
      };
      groups.set(setIndex, group);
    }
    group.count += 1;
    const state = states.get(entry.id);
    if (state) {
      group.attempted += 1;
      if (state.solved) group.solved += 1;
      if (state.wrong && !state.solved) group.mistakes += 1;
    }
  }
  return [...groups.values()].sort((a, b) => a.set_index - b.set_index);
}

export async function clientPreSets() {
  return clientPackSets("pre");
}

export function clientMistakeAndSolvedRows(meta = null) {
  const data = readStore();
  const activeIds = Array.isArray(meta?.active_ids) ? new Set(meta.active_ids) : null;
  const states = activeIds
    ? data.tables.puzzle_state.filter((s) => activeIds.has(s.puzzle_id))
    : data.tables.puzzle_state;
  const mistakes = states
    .filter((s) => s.wrong && !s.solved)
    .sort((a, b) => String(b.last_seen_at).localeCompare(String(a.last_seen_at)))
    .slice(0, 200);
  const solved = states
    .filter((s) => s.solved)
    .sort((a, b) => String(b.last_seen_at).localeCompare(String(a.last_seen_at)))
    .slice(0, 200);
  return { mistakes, solved };
}

export function clientExportAll() {
  return readStore();
}

export function clientImportAll(payload) {
  if (!payload || typeof payload !== "object" || typeof payload.tables !== "object") {
    throw new Error("not a valid export file");
  }
  const clean = emptyStore();
  const counts = {};
  for (const t of TABLES) {
    const rows = payload.tables[t] || [];
    if (!Array.isArray(rows)) throw new Error(`invalid table ${t}`);
    clean.tables[t] = rows;
    counts[t] = rows.length;
  }
  writeStore(clean);
  const rating = getUserRating(clean);
  window.CTP.rating = rating;
  return { imported: counts, rating };
}

export function clientResetAll() {
  writeStore(emptyStore());
  window.CTP.rating = START_RATING;
  return { ok: true, rating: START_RATING };
}

async function handleStaticDeck(params) {
  const store = readStore();
  const states = new Map(store.tables.puzzle_state.map((s) => [s.puzzle_id, s]));
  const now = nowIso();
  let pack = normalizePack(params.get("pack") || null);
  const track = params.get("track") || null;
  const filter = params.get("filter") || "all";
  const mode = params.get("mode") || null;
  const setParam = params.get("set") || null;

  let entries = [];
  let title = "";
  let meta = {};
  if (mode === "mistakes" || mode === "due" || mode === "solved") {
    let sourceRows;
    if (mode === "mistakes") {
      sourceRows = store.tables.puzzle_state
        .filter((s) => s.wrong && !s.solved)
        .sort((a, b) => String(b.last_seen_at).localeCompare(String(a.last_seen_at)));
      title = "Mistake review";
    } else if (mode === "due") {
      sourceRows = store.tables.puzzle_state
        .filter((s) => s.due_at && s.due_at <= now)
        .sort((a, b) => String(a.due_at).localeCompare(String(b.due_at)));
      title = "Due review";
    } else {
      sourceRows = store.tables.puzzle_state
        .filter((s) => s.solved)
        .sort((a, b) => String(b.last_seen_at).localeCompare(String(a.last_seen_at)));
      title = "Solved history";
    }
    for (const row of sourceRows.slice(0, 2000)) {
      const p = await findPuzzle(row.puzzle_id);
      if (p) entries.push(p);
    }
    pack = null;
  } else {
    if (!pack) throw new Error("unknown pack");
    const [packData, siteMeta] = await Promise.all([loadStaticPack(pack), loadStaticMeta()]);
    entries = packData.entries || [];
    if (SET_PACKS.has(pack)) {
      const setNumber = Number.parseInt(setParam || "1", 10);
      if (!Number.isFinite(setNumber) || setNumber < 1) {
        throw new Error("unknown set");
      }
      entries = [...entries]
        .sort(
          (a, b) =>
            (a.set_index || 0) - (b.set_index || 0) ||
            (a.set_position || 0) - (b.set_position || 0),
        )
        .filter((p) => (p.set_index || 1) === setNumber);
      if (!entries.length) throw new Error("unknown set");
      title = `${TITLES[pack] || pack} · ${setLabel(pack, setNumber)}`;
    } else if (pack === "p2_1" && track === "all") {
      entries = [...entries].sort((a, b) => (a.curriculum_index || 0) - (b.curriculum_index || 0));
      title = "All Thematic Practice";
    } else if (pack === "p2_1" && track) {
      entries = entries
        .filter((p) => p.track === track)
        .sort((a, b) => (a.track_index || 0) - (b.track_index || 0));
      if (!entries.length) throw new Error("unknown track");
      const label = siteMeta.track_labels?.[track] || track;
      title = label;
    } else {
      title = TITLES[pack] || pack;
    }
    meta = siteMeta.pack_meta?.[pack] || packData.meta || {};
  }

  const statusOf = (state) => {
    if (!state) return "new";
    if (state.solved) return "solved";
    if (state.wrong) return "wrong";
    if (state.revealed) return "revealed";
    return "seen";
  };

  const keep = (state) => {
    if (mode === "mistakes" || mode === "due" || mode === "solved") return true;
    if (filter === "all") return true;
    if (filter === "new") return !state;
    if (filter === "unsolved") return !(state && state.solved);
    if (filter === "solved") return Boolean(state && state.solved);
    if (filter === "wrong") return Boolean(state && state.wrong && !state.solved);
    if (filter === "revealed") return Boolean(state && state.revealed && !state.solved);
    if (filter === "due") return Boolean(state && state.due_at && state.due_at <= now);
    return true;
  };

  const visiblePack = pack || "mixed";
  const items = [];
  for (const entry of entries) {
    const state = states.get(entry.id) || null;
    if (!keep(state)) continue;
    const reveal = Boolean(state) && REVEAL_WHEN_TRIED.has(visiblePack);
    const showThemes = ["p2_1", "p1_tagged", "mixed"].includes(visiblePack) || reveal;
    items.push({
      id: entry.id,
      index: items.length,
      rating: !RATING_HIDDEN.has(visiblePack) || reveal ? entry.rating : null,
      track: showThemes ? entry.track || null : null,
      subtheme: showThemes ? entry.subtheme || null : null,
      themes: showThemes ? [...(entry.themes || [])].sort() : null,
      set_index: entry.set_index ?? null,
      set_position: entry.set_position ?? null,
      state: statusOf(state),
    });
  }

  return { pack, track, mode, filter, title, count: items.length, total: entries.length, meta, items };
}

async function staticRequest(path, options = {}) {
  const url = new URL(path, "https://ctp.local");
  const pathname = url.pathname;
  const method = (options.method || "GET").toUpperCase();
  const body = options.body ? JSON.parse(options.body) : {};

  if (pathname === "/api/deck" && method === "GET") {
    return handleStaticDeck(url.searchParams);
  }
  if (pathname.startsWith("/api/puzzle/") && method === "GET") {
    const puzzleId = decodeURIComponent(pathname.slice("/api/puzzle/".length));
    const puzzle = await findPuzzle(puzzleId);
    if (!puzzle) throw new Error("unknown puzzle");
    const store = readStore();
    const state = store.tables.puzzle_state.find((s) => s.puzzle_id === puzzleId) || null;
    return {
      puzzle: publicPuzzle(puzzle, Boolean(state) && REVEAL_WHEN_TRIED.has(puzzle.pack)),
      state,
    };
  }
  if (pathname === "/api/attempt" && method === "POST") {
    const puzzle = await findPuzzle(body.puzzle_id);
    if (!puzzle) throw new Error("unknown puzzle");
    const validation = validateMove(puzzle, body.uci, body.ply || 0);
    const response = { validation, recorded: null };
    if (validation.correct && validation.solved) {
      const firstTry = (body.wrong_moves || 0) === 0 && (body.hints || 0) === 0;
      const recorded = recordCompletion({
        puzzleId: puzzle.id,
        pack: puzzle.pack,
        track: puzzle.track,
        result: firstTry ? "solved" : "missed",
        firstTry,
        elapsedMs: body.elapsed_ms || 0,
        hints: body.hints || 0,
        wrongMoves: body.wrong_moves || 0,
        ply: validation.next_ply,
        puzzleRating: puzzle.rating,
      });
      Object.assign(response, {
        recorded,
        themes: [...(puzzle.themes || [])].sort(),
        rating: puzzle.rating,
        first_try: firstTry,
        mate_in: mateIn(puzzle.themes || []),
        note_after: puzzle.note_after || "",
      });
    }
    return response;
  }
  if (pathname === "/api/finish" && method === "POST") {
    const puzzle = await findPuzzle(body.puzzle_id);
    if (!puzzle) throw new Error("unknown puzzle");
    const result = body.result || "revealed";
    if (result === "skipped" && (body.wrong_moves || 0) === 0 && (body.hints || 0) === 0) {
      return { recorded: null, themes: [...(puzzle.themes || [])].sort() };
    }
    const recorded = recordCompletion({
      puzzleId: puzzle.id,
      pack: puzzle.pack,
      track: puzzle.track,
      result: result === "skipped" ? "missed" : "revealed",
      firstTry: false,
      elapsedMs: body.elapsed_ms || 0,
      hints: body.hints || 0,
      wrongMoves: body.wrong_moves || 0,
      ply: body.ply || 0,
      puzzleRating: puzzle.rating,
    });
    return {
      recorded,
      themes: [...(puzzle.themes || [])].sort(),
      rating: puzzle.rating,
      note_after: puzzle.note_after || "",
    };
  }
  if (pathname === "/api/hint" && method === "GET") {
    const puzzle = await findPuzzle(url.searchParams.get("puzzle_id"));
    if (!puzzle) throw new Error("unknown puzzle");
    return puzzleHint(puzzle, Number.parseInt(url.searchParams.get("ply") || "0", 10));
  }
  if (pathname === "/api/solution" && method === "GET") {
    const puzzle = await findPuzzle(url.searchParams.get("puzzle_id"));
    if (!puzzle) throw new Error("unknown puzzle");
    const moves = puzzleSolution(puzzle, Number.parseInt(url.searchParams.get("ply") || "0", 10));
    return { moves };
  }
  if (pathname === "/api/analysis" && method === "GET") {
    const puzzle = await findPuzzle(url.searchParams.get("puzzle_id"));
    if (!puzzle) throw new Error("unknown puzzle");
    return analysisLinks(puzzle, Number.parseInt(url.searchParams.get("ply") || "0", 10));
  }
  if (pathname === "/api/session" && method === "POST") {
    const data = readStore();
    const rating = getUserRating(data);
    const sid = data.tables.sessions.length + 1;
    data.tables.sessions.push({
      id: sid,
      pack: body.pack ?? null,
      track: body.track ?? null,
      mode: body.mode || "train",
      started_at: body.started_at || nowIso(),
      ended_at: nowIso(),
      total: body.total || 0,
      solved: body.solved || 0,
      first_try: body.first_try || 0,
      assisted: body.assisted || 0,
      elapsed_ms: body.elapsed_ms || 0,
      rating_before: rating,
      rating_after: rating,
    });
    writeStore(data);
    return { id: sid };
  }
  if (pathname === "/api/phase1/attempt" && method === "POST") {
    const ex = await findPhase1Example(body.example_id);
    if (!ex) throw new Error("unknown Phase 1 example");
    const validation = validateMove(ex, body.uci, body.ply || 0);
    const response = { validation, completed: false };
    if (validation.correct && validation.solved) {
      markPhase1Example(ex.track, ex.id);
      Object.assign(response, {
        completed: true,
        arrows: ex.arrows || [],
        markers: ex.markers || [],
        explanation: ex.explanation || "",
        themes: ex.themes || [],
        rating: ex.rating,
      });
    }
    return response;
  }
  if (pathname === "/api/phase1/hint" && method === "GET") {
    const ex = await findPhase1Example(url.searchParams.get("example_id"));
    if (!ex) throw new Error("unknown Phase 1 example");
    const h = puzzleHint(ex, Number.parseInt(url.searchParams.get("ply") || "0", 10));
    h.markers = ex.markers || [];
    return h;
  }
  if (pathname === "/api/phase1/solution" && method === "GET") {
    const ex = await findPhase1Example(url.searchParams.get("example_id"));
    if (!ex) throw new Error("unknown Phase 1 example");
    const moves = puzzleSolution(ex, Number.parseInt(url.searchParams.get("ply") || "0", 10));
    markPhase1Example(ex.track, ex.id);
    return {
      moves,
      arrows: ex.arrows || [],
      markers: ex.markers || [],
      explanation: ex.explanation || "",
    };
  }
  if (pathname === "/api/import" && method === "POST") {
    return clientImportAll(body);
  }
  if (pathname === "/api/reset" && method === "POST") {
    if (body.confirm !== "RESET") throw new Error("confirmation required");
    return clientResetAll();
  }
  throw new Error(`Unsupported static endpoint: ${method} ${pathname}`);
}

export async function apiJson(path, options = {}) {
  if (isStaticMode()) {
    return staticRequest(path, options);
  }
  const res = await fetch(appUrl(path), options);
  const payload = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(payload.detail || `Request failed (${res.status})`);
  }
  return payload;
}

export async function lookupPuzzle(puzzleId) {
  return findPuzzle(puzzleId);
}

export function finishSync(payload) {
  if (isStaticMode()) {
    const puzzle = findPuzzleSyncHint(payload.puzzle_id, payload.pack, payload.track, payload.rating);
    if (puzzle) {
      recordCompletion({
        puzzleId: payload.puzzle_id,
        pack: puzzle.pack,
        track: puzzle.track,
        result: "missed",
        firstTry: false,
        elapsedMs: payload.elapsed_ms || 0,
        hints: payload.hints || 0,
        wrongMoves: payload.wrong_moves || 0,
        ply: payload.ply || 0,
        puzzleRating: puzzle.rating || START_RATING,
      });
    }
    return;
  }
  navigator.sendBeacon?.(
    appUrl("/api/finish"),
    new Blob([JSON.stringify(payload)], { type: "application/json" }),
  );
}

function findPuzzleSyncHint(puzzleId, pack, track, rating) {
  const cached = puzzleCache.get(puzzleId);
  if (cached) return cached;
  if (pack && rating) return { id: puzzleId, pack, track, rating };
  const data = readStore();
  const st = data.tables.puzzle_state.find((r) => r.puzzle_id === puzzleId);
  if (st) return { id: puzzleId, pack: st.pack, track: st.track, rating: st.rating };
  return pack ? { id: puzzleId, pack, track, rating: rating || START_RATING } : null;
}
