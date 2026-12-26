import assert from "node:assert/strict";
import fs from "node:fs";
import test from "node:test";
import { Chess } from "../../app/static/vendor/chess.js";
import * as packs from "../../app/static/js/packs.js";
import * as runs from "../../app/static/js/runs.js";
import * as engine from "../../app/static/js/engine.js";
import { VisualizeSession, notationMoves } from "../../app/static/js/visualize/session.js";
import { validateBackupPayload } from "../../app/static/js/database.js";
import { Training } from "../../app/static/js/training.js";
import { createActiveClock } from "../../app/static/js/trainer_chrome.js";

const fixtures = JSON.parse(
  fs.readFileSync(new URL("./fixtures.json", import.meta.url), "utf8"),
);

test("packs: legacy aliases normalize cleanly", () => {
  for (const [legacy, canonical] of Object.entries(fixtures.legacy_packs)) {
    assert.equal(packs.normalizePack(legacy), canonical);
  }
  assert.equal(packs.normalizePack("p2_1"), "p2_1");
  assert.equal(packs.normalizePack(null), null);
});

test("packs: ratings, k-factors, visibility, and badges", () => {
  assert.equal(packs.isRated("p1_tagged"), false);
  assert.equal(packs.isRated("p1_mixed"), false);
  assert.equal(packs.isRated("pv_0"), false);
  assert.equal(packs.isRated("pv_1"), false);
  assert.equal(packs.isRated("p2_1"), true);
  assert.equal(packs.isRated("p3_1"), true);
  assert.equal(packs.isRated("p3_2"), true);
  assert.equal(packs.isRated("p3_3"), true);

  assert.equal(packs.kFactorFor("p2_1"), 2);
  assert.equal(packs.kFactorFor("p3_2"), 24);

  assert.equal(packs.showsThemes("p1_tagged"), true);
  assert.equal(packs.showsThemes("p1_mixed"), false);
  assert.equal(packs.showsThemes("p1_mixed", true), true);
  assert.equal(packs.showsRating("p3_3"), false);
  assert.equal(packs.showsRating("p3_3", true), true);

  assert.equal(packs.setLabel("p3_2", 1), "Starter Set");
  assert.equal(packs.setLabel("p3_2", 2), "Set 2");
  assert.equal(packs.setLabel("p3_1", 1), "Set 1");

  assert.deepEqual(packs.packBadge("p2_1"), { tone: "green", text: "PRACTICE" });
  assert.deepEqual(packs.packBadge("p3_2", 5), { tone: "blue", text: "SET 5" });
  assert.deepEqual(packs.packBadge("p2_1", null, "mistakes"), { tone: "green", text: "mistakes" });
});

test("chess.js fixtures: special moves and alternate checkmate", () => {
  for (const fx of fixtures.chess_moves) {
    const chess = new Chess(fx.fen);
    if (fx.alt_mate_move) {
      const m = chess.move(fx.alt_mate_move);
      assert.ok(m, `${fx.name}: alt move should be legal`);
      assert.equal(chess.isCheckmate(), true, `${fx.name}: alt move should checkmate`);
      continue;
    }
    const move = chess.move(fx.move);
    assert.ok(move, `${fx.name}: move should be legal`);
    assert.equal(move.san, fx.expected_san, `${fx.name}: SAN mismatch`);
    assert.equal(chess.fen(), fx.expected_after_fen, `${fx.name}: FEN mismatch`);
  }
});

test("runs: historical timing keeps mixed unknown durations distinct from zero", () => {
  const { mixed_unknown, all_clean, explicit_correct_ms } = fixtures.historical_timing;
  assert.equal(runs.perCorrect(mixed_unknown), "—");
  assert.equal(runs.perCorrect(all_clean), "5.0s");
  assert.equal(runs.perCorrect(explicit_correct_ms), "4.0s");
});

test("runs: start reconciles changed catalog IDs and keeps valid resume_at", () => {
  const row = runs.fresh("p2_1:fork", "Fork");
  runs.start(row, ["old_1", "old_2", "keep_1"]);
  row.data.active.results.old_1 = { total: 1, solved: 1, elapsed_ms: 4000 };
  row.data.active.pending.old_2 = 2000;
  row.data.active.resume_at = "old_2";

  runs.start(row, ["keep_1", "new_1"]);
  assert.equal(row.data.active.total, 2);
  assert.deepEqual(Object.keys(row.data.active.results), []);
  assert.deepEqual(Object.keys(row.data.active.pending), []);
  assert.equal(row.data.active.resume_at, "keep_1");
});

test("runs: project updates lifetime time, archives first 3 + latest 4, skips trial lifetime", () => {
  const row = runs.fresh("p2_1:fork", "Fork");
  const ids = ["a", "b"];
  runs.start(row, ids);

  // Mid-visit checkpoint: no outcome yet.
  let changes = runs.project({ row, ids }, "a", 3000, 3000, null);
  assert.equal(changes[0].data.lifetime_ms, 3000);
  assert.equal(changes[0].data.active.pending.a, 3000);

  // Complete 9 runs to verify retention keeps first 3 and latest 4 (cap = 7).
  let current = row;
  for (let i = 1; i <= 9; i++) {
    runs.start(current, ids);
    [current] = runs.project({ row: current, ids }, "a", i * 1000, i * 1000, "solved");
    [current] = runs.project({ row: current, ids }, "b", 1000, 1000, i % 2 === 0 ? "failed" : "solved");
  }
  assert.equal(current.data.count, 9);
  assert.deepEqual(
    current.data.history.map((h) => h.number),
    [1, 2, 3, 6, 7, 8, 9],
  );

  // Trial collections never accrue lifetime_ms.
  const trial = runs.fresh("trial:1", "Trial 1");
  runs.start(trial, ["t1"]);
  const [nextTrial] = runs.project({ row: trial, ids: ["t1"] }, "t1", 5000, 5000, "solved");
  assert.equal(nextTrial.data.lifetime_ms, 0);
});

test("runs: packProgress prefers frozen results over independent replays", () => {
  const parent = runs.fresh("p3_2", "Mixed Ladder");
  runs.startPack(parent, 2, "2026-01-01T00:00:00Z");
  parent.data.active.results["1"] = {
    number: 1,
    total: 3,
    solved: 2,
    elapsed_ms: 9000,
    correct_ms: 6000,
  };
  const replay = runs.fresh("p3_2:1", "Set 1");
  runs.start(replay, ["x"]);
  replay.data.active.results.x = { total: 1, solved: 1, elapsed_ms: 1000 };

  const progress = runs.packProgress("p3_2", [parent, replay]);
  assert.equal(progress.sets, 1);
  assert.equal(progress.partial, 0);
  assert.equal(progress.completed, 3);
  assert.equal(progress.solved, 2);
});

test("B04: parseSetNo, collectionKey, and cycle completion reject aliases and gaps", () => {
  assert.equal(packs.parseSetNo("01"), 1);
  assert.equal(packs.parseSetNo(" 12 "), 12);
  assert.equal(packs.parseSetNo(3, 5), 3);
  for (const bad of ["0", "-1", "1.5", "1abc", "", null, "6"]) {
    assert.equal(packs.parseSetNo(bad, 5), null, `should reject ${String(bad)}`);
  }
  assert.equal(runs.collectionKey({ pack: "p3_2", set: "01" }), "p3_2:1");
  assert.throws(() => runs.collectionKey({ pack: "p3_2", set: "0" }), RangeError);
  assert.throws(() => runs.collectionKey({ pack: "p3_2", set: "1x" }), RangeError);

  // Synthetic 2-set cycle: completing set 1, replaying "01", must NOT archive cycle.
  const parent = runs.fresh("p3_2", "Mixed Ladder");
  runs.startPack(parent, 2, "2026-01-01T00:00:00Z");
  const set1 = runs.fresh("p3_2:1", "Set 1");
  runs.start(set1, ["a"]);
  const [, parentAfter1] = runs.project(
    { row: set1, parent, ids: ["a"], set: "01", setCount: 2 },
    "a", 1000, 1000, "solved",
  );
  assert.equal(parentAfter1.data.count, 0);
  assert.deepEqual(Object.keys(parentAfter1.data.active.results), ["1"]);

  // Completing set 1 again under "01" keeps set 2 outstanding.
  const set1Replay = runs.fresh("p3_2:1", "Set 1");
  runs.start(set1Replay, ["a"]);
  const replayChanges = runs.project(
    { row: set1Replay, parent: parentAfter1, ids: ["a"], set: "01", setCount: 2 },
    "a", 500, 500, "solved",
  );
  assert.equal(replayChanges.length, 1);

  // Even a corrupted parent with key "01" + "1" must not complete before "2" exists.
  const corrupted = structuredClone(parentAfter1);
  corrupted.data.active.results["01"] = { total: 1, solved: 1, elapsed_ms: 500 };
  const set1Again = runs.fresh("p3_2:1", "Set 1");
  runs.start(set1Again, ["a"]);
  const set2 = runs.fresh("p3_2:2", "Set 2");
  runs.start(set2, ["b"]);
  const [, parentAfter2] = runs.project(
    { row: set2, parent: corrupted, ids: ["b"], set: 2, setCount: 2 },
    "b", 2000, 2000, "solved",
  );
  assert.equal(parentAfter2.data.count, 1);
  assert.equal(parentAfter2.data.active, undefined);
});

test("B01: delayed save on A does not taint visit B or double-score A", async () => {
  let releaseA;
  const opts = {
    loadCollections: async () => [],
    persistCollections: async () => ({ ok: true }),
    persistOutcome: async (puzzle) => {
      if (puzzle.id === "A") {
        await new Promise((resolve) => { releaseA = resolve; });
      }
      return { recorded: true };
    },
    byId: () => null,
  };

  const t = new Training(opts);
  await t.open({ pack: "pv_0", track: "mate_in_1" }, [{ id: "A" }, { id: "B" }], "V.0", {}, () => {});
  t.begin("A");
  const saveA = t.record({ id: "A", pack: "pv_0", track: "mate_in_1", rating: 1200 }, 12000, "failed");

  // Navigate to B while A's save is still in flight.
  t.begin("B");
  assert.equal(t.recorded, false);
  assert.equal(t.saved, 0);

  // Let queued task invoke persistOutcome() so releaseA is assigned.
  await Promise.resolve();
  assert.equal(typeof releaseA, "function");
  releaseA();
  await saveA;
  assert.equal(t.recorded, false, "A's late resolution must not mark B recorded");
  assert.equal(t.saved, 0, "A's elapsed time must not leak into B");

  // Now solve B cleanly — must record B as solved with its own 4000ms duration.
  await t.record({ id: "B", pack: "pv_0", track: "mate_in_1", rating: 1200 }, 4000, "solved");
  assert.equal(t.recorded, true);
  assert.equal(t.saved, 4000);
  assert.equal(t.finished.total, 2);
  assert.equal(t.finished.solved, 1);
  assert.equal(t.finished.correct_ms, 4000);
});

test("B01: rejected save leaves current visit retryable", async () => {
  let failOnce = true;
  const t = new Training({
    loadCollections: async () => [],
    persistCollections: async () => ({ ok: true }),
    persistOutcome: async () => {
      if (failOnce) {
        failOnce = false;
        throw new Error("network down");
      }
      return { recorded: true };
    },
    byId: () => null,
  });
  await t.open({ pack: "pv_0", track: "mate_in_1" }, [{ id: "A" }, { id: "B" }], "V.0", {}, () => {});
  t.begin("A");
  await assert.rejects(
    t.record({ id: "A", pack: "pv_0", track: "mate_in_1", rating: 1200 }, 3000, "failed"),
    /network down/,
  );
  assert.equal(t.recorded, false);
  await t.record({ id: "A", pack: "pv_0", track: "mate_in_1", rating: 1200 }, 5000, "failed");
  assert.equal(t.recorded, true);
  assert.equal(t.saved, 5000);
});

test("B02: active clock preserves elapsed on hide and resumes ticks and checkpoints", () => {
  let nowMs = 0;
  let intervalFn = null;
  const ticks = [];
  const checkpoints = [];
  const clock = createActiveClock({
    now: () => nowMs,
    onTick: (ms) => ticks.push(ms),
    onCheckpoint: (ms) => checkpoints.push(ms),
    setIntervalFn: (fn) => { intervalFn = fn; return 1; },
    clearIntervalFn: () => { intervalFn = null; },
  });

  clock.start(0);
  nowMs = 12000;
  const atHide = clock.pause();
  assert.equal(atHide, 12000);
  assert.equal(intervalFn, null);

  // Hidden for 2s adds nothing.
  nowMs = 14000;
  assert.equal(clock.elapsed(), 12000);

  // Resume restores both elapsed tracking and interval scheduling.
  clock.resume();
  assert.ok(intervalFn, "resume must restart tick interval");
  nowMs = 17000;
  intervalFn();
  assert.equal(clock.elapsed(), 15000);
  assert.equal(ticks.at(-1), 15000);
  assert.equal(checkpoints.at(-1), 15000);

  // Next active 5s fires another checkpoint.
  nowMs = 22000;
  intervalFn();
  assert.equal(checkpoints.at(-1), 20000);
});

test("B03: validateBackupPayload rejects every malformed fixture before writes", () => {
  for (const fx of fixtures.malformed_backups) {
    assert.throws(
      () => validateBackupPayload(fx.payload, packs.normalizePack),
      Error,
      `should reject ${fx.name}`,
    );
  }
  const duplicateKey = {
    version: 2,
    tables: {
      puzzle_state: [
        { puzzle_id: "x", pack: "p2_1", last_played_at: "2026-01-01T00:00:00Z", status: "solved", recovery_count: 0, times_failed: 0 },
        { puzzle_id: "x", pack: "p2_1", last_played_at: "2026-01-01T00:00:00Z", status: "failed", recovery_count: 0, times_failed: 1 },
      ],
      collections: [],
      rating_history: [],
      meta: [],
      phase0_learn_progress: [],
    },
  };
  assert.throws(() => validateBackupPayload(duplicateKey, packs.normalizePack), /Duplicate/);

  // Valid backup with unknown historical correct_ms (null) is accepted intact.
  const valid = {
    version: 2,
    tables: {
      puzzle_state: [],
      collections: [
        {
          key: "p2_1:fork",
          revision: 1,
          data: {
            title: "Fork",
            count: 1,
            lifetime_ms: 50000,
            history: [
              { number: 1, total: 10, solved: 8, elapsed_ms: 50000, correct_ms: null, completed_at: "2026-01-01T00:00:00Z" },
            ],
          },
        },
      ],
      rating_history: [],
      meta: [],
      phase0_learn_progress: [],
    },
  };
  const clean = validateBackupPayload(valid, packs.normalizePack);
  assert.equal(clean.collections[0].data.history[0].correct_ms, null);

  // E6 parity: solved > total and negative correct_ms must be rejected.
  const badSolved = structuredClone(valid);
  badSolved.tables.collections[0].data.history[0].solved = 11;
  assert.throws(() => validateBackupPayload(badSolved, packs.normalizePack), Error);
  const badCorrectMs = structuredClone(valid);
  badCorrectMs.tables.collections[0].data.history[0].correct_ms = -1;
  assert.throws(() => validateBackupPayload(badCorrectMs, packs.normalizePack), Error);

  // Legacy v1 backups containing `sessions` table migrate cleanly without failing.
  const v1 = {
    version: 1,
    tables: {
      puzzle_state: [
        { puzzle_id: "old1", pack: "p1", attempts: 1, wrong: 0, solved: 1, last_seen_at: "2026-01-01T00:00:00Z", total_time_ms: 2000 },
      ],
      attempts: [],
      sessions: [],
      rating_history: [],
      meta: [],
      phase0_learn_progress: [],
    },
  };
  const migrated = validateBackupPayload(v1, packs.normalizePack);
  assert.equal(migrated.puzzle_state[0].pack, "p2_1");
});

test("B07: Elo Math.round matches Python round across reachable samples", () => {
  const expected = [12, -12, 1, 18, -18, 20, -2];
  fixtures.elo_samples.forEach((s, i) => {
    const exp = 1.0 / (1.0 + 10.0 ** ((s.puzzle_rating - s.rating) / 400.0));
    const delta = Math.round(s.k * (s.score - exp));
    assert.equal(delta, expected[i]);
  });
});

test("C4: synthetic standard pack derives set counts, routing, visibility, and resume cleanly", () => {
  const syntheticPack = {
    pack: "p3_2",
    sets: [
      { set_index: 1, ids: ["s1_1", "s1_2"] },
      { set_index: 2, ids: ["s2_1", "s2_2"] },
    ],
  };
  assert.equal(packs.SET_PACKS.has(syntheticPack.pack), true);
  assert.equal(packs.showsRating(syntheticPack.pack), true);
  assert.equal(packs.showsThemes(syntheticPack.pack), false);
  assert.equal(packs.showsThemes(syntheticPack.pack, true), true);
  assert.equal(packs.packBackUrl(syntheticPack.pack), "/phase3/2");
  assert.deepEqual(packs.packBadge(syntheticPack.pack, "01"), { tone: "blue", text: "SET 01" });

  // No hardcoded defaultSets remains in PACK_META.
  for (const meta of Object.values(packs.PACK_META)) {
    assert.equal("defaultSets" in meta, false);
  }
  // Cycle completes strictly at data-derived setCount (2), not a hardcoded constant.
  const parent = runs.fresh(syntheticPack.pack, "Synthetic Ladder");
  runs.startPack(parent, syntheticPack.sets.length, "2026-01-01T00:00:00Z");
  let agg = parent;
  for (const s of syntheticPack.sets) {
    const row = runs.fresh(runs.collectionKey({ pack: syntheticPack.pack, set: s.set_index }), `Set ${s.set_index}`);
    runs.start(row, s.ids);
    const [r1] = runs.project({ row, parent: agg, ids: s.ids, set: s.set_index, setCount: syntheticPack.sets.length }, s.ids[0], 1000, 1000, "solved");
    assert.equal(r1.data.active.resume_at, s.ids[1]);
    const [, nextAgg] = runs.project({ row: r1, parent: agg, ids: s.ids, set: s.set_index, setCount: syntheticPack.sets.length }, s.ids[1], 1000, 1000, "solved");
    agg = nextAgg;
  }
  assert.equal(agg.data.count, 1);
  assert.equal(agg.data.active, undefined);
  assert.equal(agg.data.history[0].total, 4);
  assert.equal(agg.data.history[0].solved, 4);
});

test("D1–D3: engine validateMove, hint, solution, and analysisLinks", () => {
  // Multi-move tactic: setup move is moves[0], solver plays e2e4, reply e7e5, solver mates/finishes d1h5.
  const altMatePuzzle = {
    id: "alt1",
    pack: "p2_1",
    start_fen: "6k1/5ppp/8/8/8/8/5PPP/R3R1K1 w - - 0 1",
    moves: ["g8g8", "a1a8"],
    rating: 1200,
    themes: ["mateIn1"],
    solver_moves: ["a1a8"],
  };
  assert.equal(engine.validateMove(altMatePuzzle, "a1a7", 0).reason, "wrong");
  assert.equal(engine.validateMove(altMatePuzzle, "a1a7", 0).legal, true);
  assert.equal(engine.validateMove(altMatePuzzle, "a1a9", 0).legal, false);
  const altRes = engine.validateMove(altMatePuzzle, "e1e8", 0);
  assert.equal(altRes.correct, true);
  assert.equal(altRes.mate, true);
  assert.equal(altRes.alternative, true);
  assert.equal(altRes.solved, true);
  assert.deepEqual(engine.puzzleHint(altMatePuzzle, 0), { from: "a1", to: "a8", promotion: null, san: "Ra8#" });
  assert.equal(engine.puzzleSolution(altMatePuzzle, 0).length, 1);

  // Two-move line with opponent reply: intermediate move must not solve.
  const twoMove = {
    id: "tm1",
    pack: "p3_3",
    start_fen: "r1bqkbnr/pppp1ppp/2n5/4p3/2B1P3/5Q2/PPPP1PPP/RNB1K1NR w KQkq - 2 4",
    moves: ["b8c6", "f3f7", "e8e7", "f7e7"],
    rating: 1400,
    themes: ["fork"],
    solver_moves: ["f3f7", "f7e7"],
  };
  // Use a clean legal 2-move mate-like sequence instead of invalid king capture.
  const legalTwoMove = {
    id: "tm2",
    pack: "p3_3",
    start_fen: "7k/5Q2/6K1/8/8/8/8/8 w - - 0 1",
    moves: ["h8h8", "f7f6", "h8g8", "f6g7"],
    rating: 1400,
    themes: ["mateIn2"],
    solver_moves: ["f7f6", "f6g7"],
  };
  const step1 = engine.validateMove(legalTwoMove, "f7f6", 0);
  assert.equal(step1.correct, true);
  assert.equal(step1.solved, false);
  assert.equal(step1.next_ply, 2);
  assert.equal(step1.reply.uci, "h8g8");
  const linksAt0 = engine.analysisLinks(legalTwoMove, 0);
  assert.ok(!linksAt0.lichess_pgn.includes("f6") && !linksAt0.lichess_pgn.includes("Qxg7"));
  const step2 = engine.validateMove(legalTwoMove, "f6g7", 2);
  assert.equal(step2.correct, true);
  assert.equal(step2.solved, true);
  assert.equal(step2.mate, true);

  // Odd ply rejected.
  assert.throws(() => engine.boardAt(legalTwoMove, 1));
  // Hidden rating/theme policy enforced on publicPuzzle.
  const pub = engine.publicPuzzle(legalTwoMove, false);
  assert.equal(pub.rating, null);
  assert.equal(pub.themes, null);
  assert.equal(engine.publicPuzzle(legalTwoMove, true).rating, 1400);
});

test("D4–D5: ordering, mistakes, deterministic trial draw, rating bounds, and recovery", () => {
  const ordered = engine.orderPackEntries("p3_2", [
    { id: "b", set_index: 2, set_position: 1 },
    { id: "a2", set_index: 1, set_position: 2 },
    { id: "a1", set_index: 1, set_position: 1 },
  ], { setNo: "01" });
  assert.deepEqual(ordered.map((p) => p.id), ["a1", "a2"]);

  // Mistake selection excludes Phase V from general notebook drills.
  const mistakes = engine.selectMistakeStates([
    { puzzle_id: "pv1", pack: "pv_1", times_failed: 3, recovery_count: 0, last_played_at: "2026-01-03T00:00:00Z" },
    { puzzle_id: "p2a", pack: "p2_1", times_failed: 2, recovery_count: 0, last_played_at: "2026-01-02T00:00:00Z" },
    { puzzle_id: "p2b", pack: "p2_1", times_failed: 1, recovery_count: 2, last_played_at: "2026-01-04T00:00:00Z" },
  ], { catalogPuzzles: { pv1: [1400, "fork"], p2a: [1400, "fork"], p2b: [1400, "fork"] } });
  assert.deepEqual(mistakes.map((m) => m.puzzle_id), ["p2a"]);

  // Deterministic trial draw keeps existing valid IDs.
  const pool = ["t1", "t2", "t3", "t4", "t5"];
  const draw = engine.drawTrialSample(pool, ["t3", "retired"], 3, () => 0);
  assert.deepEqual(draw, ["t3", "t1", "t2"]);

  // Rating bounds & unrated packs.
  assert.equal(engine.ratingChange(1500, 1500, "p1_tagged", true).delta, 0);
  assert.equal(engine.ratingChange(1500, 1500, "pv_1", false).delta, 0);
  assert.equal(engine.ratingChange(400, 2000, "p3_2", false).after, 400);
  assert.equal(engine.ratingChange(3000, 1000, "p3_2", true).after, 3000);

  // Two consecutive independent clean solves clear a failure; relapse resets recovery.
  const p = { id: "x", pack: "p2_1", track: "fork" };
  let s = engine.nextPuzzleState(null, p, { clean: false, elapsed: 5000, now: "2026-01-01T00:00:00Z" });
  assert.equal(s.first_result, "failed");
  assert.equal(s.times_failed, 1);
  assert.equal(s.recovery_count, 0);
  s = engine.nextPuzzleState(s, p, { clean: true, elapsed: 3000, now: "2026-01-02T00:00:00Z" });
  assert.equal(s.first_result, "failed");
  assert.equal(s.first_time_ms, 5000);
  assert.equal(s.recovery_count, 1);
  s = engine.nextPuzzleState(s, p, { clean: false, elapsed: 4000, now: "2026-01-03T00:00:00Z" });
  assert.equal(s.recovery_count, 0);
  s = engine.nextPuzzleState(s, p, { clean: true, elapsed: 2000, now: "2026-01-04T00:00:00Z" });
  s = engine.nextPuzzleState(s, p, { clean: true, elapsed: 1500, now: "2026-01-05T00:00:00Z" });
  assert.equal(s.recovery_count, 2);
});

test("D7: VisualizeSession runs purely in Node without cm-chessboard", () => {
  const item = {
    fen: "6k1/5ppp/8/8/8/8/5PPP/3R2K1 w - - 0 40",
    moves: ["d1d7", "h7h6"],
    solution: ["d7d8", "g8h7"],
  };
  const live = new VisualizeSession(item, { depth: 0, mode: "frozen" });
  assert.equal(live.phase, "solve");
  assert.equal(live.remaining, 0);

  const blind = new VisualizeSession(item, { depth: 2, mode: "blind" });
  assert.equal(blind.phase, "study");
  assert.equal(typeof blind.displayFen, "string");
  assert.deepEqual(notationMoves(blind.history, 0), ["40. Rd7 h6"]);
  blind.start();
  assert.equal(blind.displayFen, null);
  assert.equal(blind.attempt("a1a2").status, "retry");
  const cont = blind.attempt("d7d8");
  assert.equal(cont.status, "continue");
  blind.showSolution();
  assert.equal(blind.phase, "review");
  assert.ok(blind.review.length >= 4);
});
