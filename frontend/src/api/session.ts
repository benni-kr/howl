import { useSyncExternalStore } from "react";

export const API_BASE_URL = import.meta.env.VITE_API_URL || "/api";

type Actor = { id: string; role: "guest" | "player" | "admin" | "evaluator"; alias: string };
type Session = { token: string; actor: Actor; expires_at: number };
let current: Session | null = null;
const listeners = new Set<() => void>();
const subscribe = (listener: () => void) => {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
};
function setSession(session: Session | null) {
  current = session;
  listeners.forEach((listener) => listener());
}
export function useSession() {
  return useSyncExternalStore(subscribe, () => current);
}

export async function apiFetch(input: string, init?: RequestInit) {
  const headers = new Headers(init?.headers);
  const token = current?.token;
  if (token) headers.set("Authorization", `Bearer ${token}`);
  const response = await fetch(input, {
    ...init,
    headers,
    redirect: "error",
    referrerPolicy: "no-referrer",
  });
  if (response.status === 401 && token && token === current?.token) setSession(null);
  return response;
}

export async function signIn(mode: "guest" | "register" | "login", username = "", password = "") {
  const response = await fetch(`${API_BASE_URL}/auth/${mode}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: mode === "guest" ? undefined : JSON.stringify({ username, password }),
    redirect: "error",
    referrerPolicy: "no-referrer",
  });
  if (!response.ok) {
    if (response.status === 429) throw new Error("Too many attempts. Please wait a minute.");
    if (response.status === 401) throw new Error("Check your username and password.");
    if ([403, 409].includes(response.status)) throw new Error("That name is unavailable.");
    throw new Error("Could not sign in. Please try again.");
  }
  setSession(await response.json());
}

export async function signOut() {
  const response = await apiFetch(`${API_BASE_URL}/auth/logout`, { method: "POST" });
  if (!response.ok && response.status !== 401) throw new Error("Could not end session.");
  setSession(null);
}

export async function rename(alias: string) {
  const active = current;
  if (!active) return;
  const response = await apiFetch(`${API_BASE_URL}/auth/alias`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ alias }),
  });
  if (!response.ok) throw new Error("Could not update this name.");
  const actor = await response.json();
  if (current === active) setSession({ ...active, actor });
}

export function cleanLink(url: URL) {
  const guest =
    url.searchParams.get("guest") === "1" || url.searchParams.get("access") === "howl-guest";
  for (const field of ["guest", "access", "token"]) url.searchParams.delete(field);
  return guest;
}
