const $ = (id) => document.getElementById(id);

const stepData = JSON.parse($("admin-step-data").textContent || "[]");
const stepNodes = [...document.querySelectorAll(".admin-step")];
const lineNodes = [...document.querySelectorAll(".line-item")];
let current = 0;
let playTimer = null;

function stepLabel(step) {
  if (!step || step.index === 0) return "Start";
  const total = stepData.length - 1;
  return `Move ${step.index} / ${total}${step.san ? ` · ${step.san}` : ""}`;
}

function showStep(index) {
  if (!stepData.length) return;
  current = Math.max(0, Math.min(index, stepData.length - 1));
  for (const node of stepNodes) {
    node.classList.toggle("hidden", Number(node.dataset.index) !== current);
  }
  for (const node of lineNodes) {
    node.classList.toggle("active", Number(node.dataset.lineIndex) === current);
  }
  const step = stepData[current];
  $("step-label").textContent = stepLabel(step);
  $("analyze-lichess").href = step.lichess_position;
  $("analyze-lichess-pgn").href = step.lichess_pgn;
  $("analyze-chesscom").href = step.chesscom;
  $("step-prev").disabled = current === 0;
  $("step-next").disabled = current === stepData.length - 1;
}

function stopPlay() {
  if (playTimer) clearInterval(playTimer);
  playTimer = null;
  $("step-play").textContent = "▶ Play";
}

function togglePlay() {
  if (playTimer) {
    stopPlay();
    return;
  }
  if (current >= stepData.length - 1) showStep(0);
  $("step-play").textContent = "❚❚ Pause";
  playTimer = setInterval(() => {
    if (current >= stepData.length - 1) {
      stopPlay();
      return;
    }
    showStep(current + 1);
  }, 950);
}

$("step-first").addEventListener("click", () => {
  stopPlay();
  showStep(0);
});
$("step-prev").addEventListener("click", () => {
  stopPlay();
  showStep(current - 1);
});
$("step-next").addEventListener("click", () => {
  stopPlay();
  showStep(current + 1);
});
$("step-last").addEventListener("click", () => {
  stopPlay();
  showStep(stepData.length - 1);
});
$("step-play").addEventListener("click", togglePlay);

async function copyText(text, label) {
  try {
    await navigator.clipboard.writeText(text);
    window.toast(`${label} copied`);
  } catch {
    window.toast("Could not copy", true);
  }
}

$("copy-fen").addEventListener("click", () => copyText(stepData[current].fen, "FEN"));
$("copy-pgn").addEventListener("click", () => copyText(stepData[current].pgn, "PGN"));

function redirectWithBack(target) {
  const back = new URLSearchParams(location.search).get("back");
  if (!back) {
    location.href = target;
    return;
  }
  const sep = target.includes("?") ? "&" : "?";
  location.href = `${target}${sep}back=${encodeURIComponent(back)}`;
}

document.querySelectorAll(".swap-btn").forEach((btn) => {
  btn.addEventListener("click", async () => {
    const newId = btn.dataset.newId;
    if (!newId) return;
    const puzzleId = $("admin-viewer").dataset.puzzleId;
    if (!confirm(`Swap ${newId} into this slot? The original can be restored later.`)) return;
    btn.disabled = true;
    btn.textContent = "Swapping…";
    try {
      const res = await fetch("/api/admin/swap", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ puzzle_id: puzzleId, new_id: newId }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Swap failed");
      redirectWithBack(data.redirect);
    } catch (err) {
      btn.disabled = false;
      btn.textContent = "Swap in";
      window.toast(err.message || "Swap failed", true);
    }
  });
});

const pendingBtn = $("pending-btn");
pendingBtn.addEventListener("click", async () => {
  const next = pendingBtn.dataset.pending !== "1";
  const puzzleId = $("admin-viewer").dataset.puzzleId;
  pendingBtn.disabled = true;
  try {
    const res = await fetch("/api/admin/pending", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ puzzle_id: puzzleId, pending: next }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Could not update pending state");
    pendingBtn.dataset.pending = next ? "1" : "0";
    pendingBtn.textContent = next ? "✓ Pending" : "Mark pending";
    pendingBtn.classList.toggle("yellow", next);
    window.toast(next ? "Marked pending" : "Removed from pending");
  } catch (err) {
    window.toast(err.message || "Could not update pending state", true);
  } finally {
    pendingBtn.disabled = false;
  }
});

const restoreBtn = $("restore-btn");
if (restoreBtn) {
  restoreBtn.addEventListener("click", async () => {
    if (!confirm("Restore the original puzzle to this slot?")) return;
    restoreBtn.disabled = true;
    try {
      const res = await fetch("/api/admin/restore", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ puzzle_id: restoreBtn.dataset.slot }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Restore failed");
      redirectWithBack(data.redirect);
    } catch (err) {
      restoreBtn.disabled = false;
      window.toast(err.message || "Restore failed", true);
    }
  });
}

const customForm = $("custom-form");
if (customForm) {
  customForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    const slotId = $("admin-viewer").dataset.puzzleId;
    const button = customForm.querySelector("button[type=submit]");
    const payload = {
      puzzle_id: slotId,
      fen: $("custom-fen").value.trim(),
      moves: $("custom-moves").value.trim(),
      rating: Number.parseInt($("custom-rating").value, 10) || null,
      themes: $("custom-themes").value.trim(),
    };
    if (!payload.fen || !payload.moves) {
      window.toast("Enter a FEN and a solution line", true);
      return;
    }
    button.disabled = true;
    button.textContent = "Swapping…";
    try {
      const res = await fetch("/api/admin/custom", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Custom puzzle rejected");
      redirectWithBack(data.redirect);
    } catch (err) {
      window.toast(err.message || "Custom puzzle rejected", true);
      button.disabled = false;
      button.textContent = "Swap in custom puzzle";
    }
  });
}

const noteForm = $("note-form");
if (noteForm) {
  noteForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    const puzzleId = $("admin-viewer").dataset.puzzleId;
    const btn = noteForm.querySelector("button[type=submit]");
    btn.disabled = true;
    try {
      const res = await fetch("/api/admin/note", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          puzzle_id: puzzleId,
          before: $("note-before").value,
          after: $("note-after").value,
        }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Could not save notes");
      window.toast("Puzzle notes saved");
    } catch (err) {
      window.toast(err.message || "Could not save notes", true);
    } finally {
      btn.disabled = false;
    }
  });
}

window.addEventListener("keydown", (event) => {
  const target = event.target;
  if (target && ["INPUT", "TEXTAREA", "SELECT"].includes(target.tagName)) return;
  if (event.key === "ArrowLeft") {
    event.preventDefault();
    stopPlay();
    showStep(current - 1);
  } else if (event.key === "ArrowRight") {
    event.preventDefault();
    stopPlay();
    showStep(current + 1);
  } else if (event.key === " ") {
    event.preventDefault();
    togglePlay();
  }
});

showStep(0);
