export type Theme = "light" | "dark";
export interface ViewPreferences {
  theme: Theme;
  chatsExpanded: boolean;
  activityExpanded: boolean;
  settingsExpanded: boolean;
}
const STORAGE_KEY = "multi-agent-chat:view-preferences:v1";

export function parseViewPreferences(raw: string | null, prefersDark = false): ViewPreferences {
  const defaults: ViewPreferences = {
    theme: prefersDark ? "dark" : "light",
    chatsExpanded: false,
    activityExpanded: false,
    settingsExpanded: false,
  };
  try {
    const value = raw ? JSON.parse(raw) : null;
    if (!value || typeof value !== "object") return defaults;
    return {
      theme: value.theme === "dark" || value.theme === "light" ? value.theme : defaults.theme,
      chatsExpanded: value.chatsExpanded === true,
      activityExpanded: value.activityExpanded === true,
      settingsExpanded: value.settingsExpanded === true,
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
