const KEY = "ctp.settings";

export const UI_THEMES = ["pastel", "xp", "dark", "light", "retro90s"];

export const DEFAULTS = {
  uiTheme: "pastel",
  theme: "green",
  pieces: "pieces/standard.svg",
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
