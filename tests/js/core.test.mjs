import assert from "node:assert/strict";
import fs from "node:fs";
import test from "node:test";
import { Chess } from "../../app/static/vendor/chess.js";
import * as packs from "../../app/static/js/packs.js";
import * as runs from "../../app/static/js/runs.js";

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

test("runs: B04 regression placeholder — leading-zero set alias", { todo: "Fix in Section B (B04)" }, () => {
  assert.equal(runs.collectionKey({ pack: "p3_2", set: "01" }), "p3_2:1");
});

test("B01 regression placeholder — delayed save must not taint next visit", { todo: "Fix in Section B (B01)" }, () => {
  assert.fail("Pending Section B");
});

test("B02 regression placeholder — Visualize timer preserves elapsed on tab hide", { todo: "Fix in Section B (B02)" }, () => {
  assert.fail("Pending Section B");
});

test("B03 regression placeholder — import rejects array active.results and pending", { todo: "Fix in Section B (B03)" }, () => {
  assert.fail("Pending Section B");
});
