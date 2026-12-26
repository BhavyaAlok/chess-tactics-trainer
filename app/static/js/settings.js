const KEY = "ctp.settings";

export const UI_THEMES = ["pastel", "xp", "dark", "light", "retro90s"];

export const PIECES_3D_SETS = ["staunton", "walnut", "deco"];
export const BOARD_3D_THEMES = ["wood", "green"];

export const DEFAULTS = {
  uiTheme: "pastel",
  theme: "green",
  pieces: "pieces/standard.svg",
  board3d: false,
  board3dTheme: "wood",
  pieces3d: "staunton",
  animation: 150,
  coords: true,
  sound: true,
  autonext: false,
};

export function readSettings() {
  try {
    const raw = JSON.parse(localStorage.getItem(KEY) || "{}");
    const merged = { ...DEFAULTS, ...raw };
    if (!UI_THEMES.includes(merged.uiTheme)) merged.uiTheme = DEFAULTS.uiTheme;
    if (!PIECES_3D_SETS.includes(merged.pieces3d)) merged.pieces3d = DEFAULTS.pieces3d;
    if (!BOARD_3D_THEMES.includes(merged.board3dTheme)) merged.board3dTheme = DEFAULTS.board3dTheme;
    return merged;
  } catch {
    return { ...DEFAULTS };
  }
}

export function applyUiTheme(uiTheme) {
  const chosen = UI_THEMES.includes(uiTheme) ? uiTheme : DEFAULTS.uiTheme;
  document.documentElement.dataset.uiTheme = chosen;
  return chosen;
}

export function writeSettings(next) {
  const saved = { ...DEFAULTS, ...next };
  if (!UI_THEMES.includes(saved.uiTheme)) saved.uiTheme = DEFAULTS.uiTheme;
  localStorage.setItem(KEY, JSON.stringify(saved));
  applyUiTheme(saved.uiTheme);
  return saved;
}
