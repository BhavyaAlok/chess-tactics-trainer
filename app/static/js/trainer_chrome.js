/**
 * Shared UI chrome and helpers for `/play` and `/visualize/play`:
 * popovers, fullscreen toggle, mobile drawer, responsive header/panel placement,
 * 3D toggle button, clock formatter, clipboard helper, and numbered move rows.
 */

const MOBILE_MQ = "(max-width: 959px)";

export function fmtClock(ms) {
  const s = Math.max(0, Math.floor(ms / 1000));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
}

export async function copyTextWithToast(text, message = "FEN copied.") {
  try {
    await navigator.clipboard.writeText(text);
    window.toast(message);
  } catch {
    window.toast(text);
  }
}

export function buildNumberedMoveRows(startFen, items) {
  const parts = String(startFen || "").split(" ");
  let moveNo = Number(parts[5] || 1) || 1;
  let whiteTurn = (parts[1] || "w") === "w";
  const rows = [];
  for (const item of items) {
    if (whiteTurn) {
      rows.push({ num: moveNo, white: item, black: null });
    } else if (rows.length && rows[rows.length - 1].black === null) {
      rows[rows.length - 1].black = item;
      moveNo += 1;
    } else {
      rows.push({ num: moveNo, white: null, black: item });
      moveNo += 1;
    }
    whiteTurn = !whiteTurn;
  }
  return rows;
}

export function bindBoard3DToggle(btn, settings, saveSettings, onToggle) {
  if (!btn) return () => {};
  const sync = () => {
    const on = Boolean(settings.board3d);
    btn.setAttribute("aria-pressed", String(on));
    btn.classList.toggle("primary", on);
    btn.textContent = on ? "2D board" : "3D board";
  };
  sync();
  btn.addEventListener("click", () => {
    settings.board3d = !settings.board3d;
    saveSettings(settings);
    sync();
    onToggle?.(settings.board3d);
  });
  return sync;
}

export function mountTrainerChrome({
  menuBtnId,
  menuId,
  settingsBtnId,
  settingsId,
  fullscreenBtnId,
  mobileToolsId,
  iconToolsId,
  analysisBtnId = "analysis-btn",
  analysisPanelId = "analysis-panel",
}) {
  const byId = (id) => (id ? document.getElementById(id) : null);
  const menuBtn = byId(menuBtnId);
  const menu = byId(menuId);
  const settingsBtn = byId(settingsBtnId);
  const settingsMenu = byId(settingsId);
  const fullscreenBtn = byId(fullscreenBtnId);
  const analysisBtn = byId(analysisBtnId);
  const analysisPanel = byId(analysisPanelId);
  const panel = byId("play-panel");
  const backdrop = byId("play-drawer-backdrop");
  const peek = byId("play-drawer-peek");
  const closeBtn = byId("play-drawer-close");

  const setOpen = (el, btn, open) => {
    if (!el) return;
    el.classList.toggle("hidden", !open);
    btn?.setAttribute("aria-expanded", String(open));
  };

  const closeMenu = () => setOpen(menu, menuBtn, false);
  const closeSettings = () => setOpen(settingsMenu, settingsBtn, false);
  const closeAnalysis = () => setOpen(analysisPanel, analysisBtn, false);

  const setFullscreen = (on) => {
    document.body.classList.toggle("play-fullscreen", on);
    if (!fullscreenBtn) return;
    fullscreenBtn.setAttribute("aria-pressed", String(on));
    fullscreenBtn.setAttribute("aria-label", on ? "Exit full screen" : "Full screen");
    fullscreenBtn.title = on ? "Exit full screen (Esc)" : "Full screen";
    fullscreenBtn.classList.toggle("is-active", on);
  };

  const setDrawer = (open) => {
    if (!panel) return;
    panel.classList.toggle("is-open", open);
    if (backdrop) backdrop.hidden = !open;
    peek?.setAttribute("aria-expanded", String(open));
  };

  menuBtn?.addEventListener("click", (event) => {
    event.stopPropagation();
    const open = menu.classList.contains("hidden");
    closeSettings();
    closeAnalysis();
    setOpen(menu, menuBtn, open);
  });

  settingsBtn?.addEventListener("click", (event) => {
    event.stopPropagation();
    const open = settingsMenu.classList.contains("hidden");
    closeMenu();
    closeAnalysis();
    setOpen(settingsMenu, settingsBtn, open);
  });

  fullscreenBtn?.addEventListener("click", () => {
    setFullscreen(!document.body.classList.contains("play-fullscreen"));
  });

  peek?.addEventListener("click", () => {
    setDrawer(!panel?.classList.contains("is-open"));
  });
  closeBtn?.addEventListener("click", () => setDrawer(false));
  backdrop?.addEventListener("click", () => setDrawer(false));

  const mq = window.matchMedia(MOBILE_MQ);
  const syncPlacement = () => {
    const mobileTools = byId(mobileToolsId);
    const timerRow = document.querySelector(".play-timer-row");
    const panelActions = document.querySelector(".play-panel-actions");
    const iconTools = byId(iconToolsId);
    const timerEl = byId("timer");
    if (mq.matches) {
      if (mobileTools && timerEl && !mobileTools.contains(timerEl)) mobileTools.prepend(timerEl);
      if (mobileTools && iconTools && !mobileTools.contains(iconTools)) mobileTools.append(iconTools);
    } else {
      setDrawer(false);
      if (timerRow && timerEl && !timerRow.contains(timerEl)) timerRow.prepend(timerEl);
      if (panelActions && iconTools && !panelActions.contains(iconTools)) panelActions.prepend(iconTools);
    }
  };
  syncPlacement();
  mq.addEventListener?.("change", syncPlacement);

  document.addEventListener("click", (event) => {
    const t = event.target;
    if (menu && !menu.classList.contains("hidden") && !menu.contains(t) && !menuBtn?.contains(t)) {
      closeMenu();
    }
    if (settingsMenu && !settingsMenu.classList.contains("hidden") && !settingsMenu.contains(t) && !settingsBtn?.contains(t)) {
      closeSettings();
    }
    if (analysisPanel && !analysisPanel.classList.contains("hidden") && !analysisPanel.contains(t) && !analysisBtn?.contains(t)) {
      closeAnalysis();
    }
  });

  return {
    closeMenu,
    closeSettings,
    closeAnalysis,
    setFullscreen,
    setDrawer,
    isDrawerOpen: () => Boolean(panel?.classList.contains("is-open")),
    isFullscreen: () => document.body.classList.contains("play-fullscreen"),
    isMenuOpen: () => Boolean(menu && !menu.classList.contains("hidden")),
    isSettingsOpen: () => Boolean(settingsMenu && !settingsMenu.classList.contains("hidden")),
  };
}

// Monotonic active-time clock shared across trainer views.
// Pause always accumulates the running segment once without inspecting document.hidden.
export function createActiveClock({
  now = () => Date.now(),
  onTick = () => {},
  onCheckpoint = () => {},
  intervalMs = 1000,
  checkpointEveryMs = 5000,
  setIntervalFn = setInterval,
  clearIntervalFn = clearInterval,
} = {}) {
  let accumulated = 0;
  let startedAt = null;
  let lastCheckpointed = 0;
  let started = false;
  let timerId = null;

  const elapsed = () =>
    accumulated + (startedAt === null ? 0 : Math.max(0, now() - startedAt));

  const stopInterval = () => {
    if (timerId !== null) {
      clearIntervalFn(timerId);
      timerId = null;
    }
  };

  const pause = () => {
    if (startedAt !== null) {
      accumulated += Math.max(0, now() - startedAt);
      startedAt = null;
    }
    stopInterval();
    return accumulated;
  };

  const checkTick = () => {
    const ms = elapsed();
    onTick(ms);
    if (ms - lastCheckpointed >= checkpointEveryMs) {
      lastCheckpointed = ms;
      onCheckpoint(ms);
    }
  };

  const resume = () => {
    if (!started) return;
    if (startedAt === null) startedAt = now();
    if (timerId === null) {
      timerId = setIntervalFn(checkTick, intervalMs);
    }
  };

  const start = (initialMs = accumulated) => {
    if (started) return;
    pause();
    started = true;
    accumulated = initialMs;
    lastCheckpointed = initialMs;
    resume();
    onTick(elapsed());
  };

  const reset = (initialMs = 0) => {
    pause();
    started = false;
    accumulated = initialMs;
    lastCheckpointed = initialMs;
    onTick(initialMs);
  };

  return {
    elapsed,
    start,
    pause,
    resume,
    reset,
    isStarted: () => started,
    isRunning: () => startedAt !== null,
  };
}
