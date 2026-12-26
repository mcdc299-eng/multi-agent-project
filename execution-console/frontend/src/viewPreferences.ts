export type Theme = "light" | "dark";
export type PanelName = "chats" | "activity" | "settings";
export const PANEL_LIMITS = {
  chats: { min: 220, max: 760, default: 244 },
  activity: { min: 252, max: 900, default: 286 },
  settings: { min: 320, max: 1000, default: 420 },
} as const;
export interface ViewPreferences {
  theme: Theme;
  chatsWidth: number;
  activityWidth: number;
  settingsWidth: number;
}
const STORAGE_KEY = "multi-agent-chat:view-preferences:v1";

export function clampPanelWidth(panel: PanelName, value: number, maxWidth: number = PANEL_LIMITS[panel].max): number {
  const {min, max, default: initial} = PANEL_LIMITS[panel];
  if (!Number.isFinite(value)) return initial;
  return Math.round(Math.min(Math.max(min, Math.min(max, maxWidth)), Math.max(min, value)));
}

export function widthAfterPointerMove(panel: PanelName, initialWidth: number, deltaX: number, maxWidth: number): number {
  return clampPanelWidth(panel, initialWidth + (panel === "chats" ? deltaX : -deltaX), maxWidth);
}

/** Keep the conversation usable while adjacent desktop panels are visible. */
export function availablePanelWidth(panel: PanelName, viewportWidth: number, otherPanelWidth = 0): number {
  const limit = PANEL_LIMITS[panel];
  if (panel === "settings" || (panel === "chats" && viewportWidth < 920) || (panel === "activity" && viewportWidth < 1120)) {
    return Math.max(limit.min, Math.min(limit.max, viewportWidth - 24));
  }
  return Math.max(limit.min, Math.min(limit.max, viewportWidth - 360 - otherPanelWidth - 16));
}

/** Fit both desktop panels without shrinking the central chat below 360px.
 * Preserve saved preferred widths across browser window resizing. */
export function fittedPanelWidths(preferences: ViewPreferences, viewport: number, chatsOpen: boolean, activityOpen: boolean): ViewPreferences {
  const fitted = {...preferences};
  if (chatsOpen && viewport >= 920) fitted.chatsWidth = clampPanelWidth("chats", fitted.chatsWidth, availablePanelWidth("chats", viewport, viewport >= 1120 && activityOpen ? PANEL_LIMITS.activity.min : 0));
  if (activityOpen && viewport >= 1120) fitted.activityWidth = clampPanelWidth("activity", fitted.activityWidth, availablePanelWidth("activity", viewport, chatsOpen ? fitted.chatsWidth : 0));
  return fitted;
}

export function parseViewPreferences(raw: string | null, prefersDark = false): ViewPreferences {
  const defaults: ViewPreferences = {
    theme: prefersDark ? "dark" : "light",
    chatsWidth: PANEL_LIMITS.chats.default,
    activityWidth: PANEL_LIMITS.activity.default,
    settingsWidth: PANEL_LIMITS.settings.default,
  };
  try {
    const value = raw ? JSON.parse(raw) : null;
    if (!value || typeof value !== "object") return defaults;
    return {
      theme: value.theme === "dark" || value.theme === "light" ? value.theme : defaults.theme,
      chatsWidth: typeof value.chatsWidth === "number" ? clampPanelWidth("chats", value.chatsWidth) : value.chatsExpanded === true ? 400 : defaults.chatsWidth,
      activityWidth: typeof value.activityWidth === "number" ? clampPanelWidth("activity", value.activityWidth) : value.activityExpanded === true ? 480 : defaults.activityWidth,
      settingsWidth: typeof value.settingsWidth === "number" ? clampPanelWidth("settings", value.settingsWidth) : value.settingsExpanded === true ? 760 : defaults.settingsWidth,
    };
  } catch { return defaults; }
}

export function readViewPreferences(): ViewPreferences {
  const prefersDark = typeof window !== "undefined" && typeof window.matchMedia === "function" && window.matchMedia("(prefers-color-scheme: dark)").matches;
  try { return parseViewPreferences(window.localStorage.getItem(STORAGE_KEY), prefersDark); }
  catch { return parseViewPreferences(null, prefersDark); }
}

export function saveViewPreferences(value: ViewPreferences) {
  try { window.localStorage.setItem(STORAGE_KEY, JSON.stringify(value)); }
  catch { /* private or disabled storage: preferences remain valid for this session */ }
}
