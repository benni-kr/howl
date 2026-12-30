import { defaultSettings, THEMES } from "./settingsSlice";

export function readPreference(key: string): string | null {
  try {
    return localStorage.getItem(key);
  } catch {
    return null;
  }
}

export function writePreference(key: string, value: string): void {
  try {
    localStorage.setItem(key, value);
  } catch {
    // Preferences are optional; blocked storage must not interrupt gameplay.
  }
}

export function removePreference(key: string): void {
  try {
    localStorage.removeItem(key);
  } catch {
    // Old session keys are never read, even if they cannot be removed.
  }
}

function readObject(key: string): Record<string, unknown> {
  try {
    return asObject(JSON.parse(readPreference(key) ?? "{}"));
  } catch {
    return {};
  }
}

function asObject(value: unknown): Record<string, unknown> {
  return value !== null && typeof value === "object" && !Array.isArray(value)
    ? (value as Record<string, unknown>)
    : {};
}

export function loadPreferences() {
  const saved = readObject("howl_settings");
  const settings = { ...defaultSettings };
  if (saved.mode === "light" || saved.mode === "dark") settings.mode = saved.mode;
  const theme = THEMES.find(({ id }) => id === saved.colorId);
  if (theme) settings.colorId = theme.id;
  for (const key of ["showGridIndices", "showCoordinateSystem", "showGridLines"] as const) {
    const value = saved[key];
    if (typeof value === "boolean") settings[key] = value;
  }
  const tutorialsSeen = Object.fromEntries(
    Object.entries(asObject(readObject("howl_user_prefs").tutorialsSeen)).filter(
      ([, value]) => value === true,
    ),
  ) as Record<string, boolean>;
  return { settings, userPreferences: { tutorialsSeen, activeTooltip: null } };
}
