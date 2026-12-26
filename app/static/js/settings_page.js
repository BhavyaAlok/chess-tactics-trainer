import { readSettings, writeSettings } from "./settings.js";
import { apiJson } from "./backend.js";

const fields = {
  uiTheme: document.getElementById("ui-theme"),
  theme: document.getElementById("theme"),
  pieces: document.getElementById("pieces"),
  animation: document.getElementById("animation"),
  board3d: document.getElementById("board3d"),
  board3dTheme: document.getElementById("board3d-theme"),
  pieces3d: document.getElementById("pieces3d"),
  coords: document.getElementById("coords"),
  sound: document.getElementById("sound"),
  autonext: document.getElementById("autonext"),
};

function load() {
  const s = readSettings();
  fields.uiTheme.value = s.uiTheme;
  fields.theme.value = s.theme;
  fields.pieces.value = s.pieces;
  fields.animation.value = String(s.animation);
  fields.board3d.checked = Boolean(s.board3d);
  fields.board3dTheme.value = s.board3dTheme || "wood";
  fields.pieces3d.value = s.pieces3d || "walnut";
  fields.coords.checked = s.coords;
  fields.sound.checked = s.sound;
  fields.autonext.checked = s.autonext;
}

function save() {
  document.documentElement.dataset.uiTheme = fields.uiTheme.value;
  writeSettings({
    uiTheme: fields.uiTheme.value,
    theme: fields.theme.value,
    pieces: fields.pieces.value,
    animation: Number(fields.animation.value),
    board3d: fields.board3d.checked,
    board3dTheme: fields.board3dTheme.value,
    pieces3d: fields.pieces3d.value,
    coords: fields.coords.checked,
    sound: fields.sound.checked,
    autonext: fields.autonext.checked,
  });
  window.toast("Settings saved");
}

load();
Object.values(fields).forEach((el) => el.addEventListener("change", save));

const backupKey = "ctp.last-export:" + window.CTP.basePath;
const backupDate = document.getElementById("backup-date");

function showBackupDate() {
  const time = Number(localStorage.getItem(backupKey));
  const days = Math.floor((Date.now() - time) / 86400000);
  backupDate.textContent = !time
    ? "No backup downloaded in this browser yet."
    : "Last backup requested here on " + new Date(time).toLocaleDateString() +
      (days >= 30 ? " · " + days + " days ago. Download a fresh copy." : "");
  backupDate.style.color = time && days >= 30 ? "var(--red)" : "";
}

showBackupDate();
apiJson("/api/export").then(({ tables }) => {
  const count = tables.collections
    .filter((r) => !r.key.startsWith("trial:") && !["p3_2", "p3_3"].includes(r.key))
    .reduce((n, r) => n + r.data.count, 0);
  document.getElementById("backup-info").textContent =
    tables.puzzle_state.length + " puzzle records · " + count + " finished collection runs";
}).catch((err) => window.toast(err.message, true));

document.getElementById("export-btn").addEventListener("click", async (e) => {
  e.preventDefault();
  try {
    const data = await apiJson("/api/export");
    const blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "tactics-progress.json";
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
    localStorage.setItem(backupKey, String(Date.now()));
    showBackupDate();
  } catch (err) {
    window.toast(err.message || "Export failed", true);
  }
});

document.getElementById("import-file").addEventListener("change", async (e) => {
  const file = e.target.files[0];
  if (!file) return;
  try {
    const payload = JSON.parse(await file.text());
    await apiJson("/api/import", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    localStorage.removeItem(backupKey);
    window.toast("Progress imported");
    setTimeout(() => location.reload(), 700);
  } catch (err) {
    window.toast(err.message || "Import failed", true);
  } finally {
    e.target.value = "";
  }
});

document.getElementById("reset-btn").addEventListener("click", async () => {
  const word = document.getElementById("reset-word").value.trim();
  if (word !== "RESET") {
    window.toast("Type RESET to confirm", true);
    return;
  }
  if (!confirm("Erase all puzzle results, runs and ratings?")) return;
  try {
    await apiJson("/api/reset", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ confirm: "RESET" }),
    });
    for (let i = localStorage.length - 1; i >= 0; i--) {
      const k = localStorage.key(i);
      if (k && k.startsWith("ctp.resume:")) localStorage.removeItem(k);
    }
    localStorage.removeItem(backupKey);
    window.toast("Progress erased");
    setTimeout(() => location.reload(), 700);
  } catch (err) {
    window.toast(err.message || "Reset failed", true);
  }
});
