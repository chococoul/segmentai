import { API_BASE_URL } from "./api";

export type Role = "admin" | "commercial" | "lecture";

export type AuthUser = {
  id: number;
  email: string;
  nom: string;
  role: Role;
  active: boolean;
};

const TOKEN_KEY = "segmentai_token";
const USER_KEY = "segmentai_user";

export function getToken(): string {
  return localStorage.getItem(TOKEN_KEY) ?? "";
}

export function getStoredUser(): AuthUser | null {
  const raw = localStorage.getItem(USER_KEY);
  if (!raw) return null;
  try {
    return JSON.parse(raw) as AuthUser;
  } catch {
    return null;
  }
}

export function setSession(token: string, user: AuthUser) {
  localStorage.setItem(TOKEN_KEY, token);
  localStorage.setItem(USER_KEY, JSON.stringify(user));
}

export function clearSession() {
  localStorage.removeItem(TOKEN_KEY);
  localStorage.removeItem(USER_KEY);
}

export function authHeaders(): Record<string, string> {
  const token = getToken();
  return token ? { Authorization: `Bearer ${token}` } : {};
}

export async function fetchAuthStatus(): Promise<{ auth_disabled: boolean }> {
  const res = await fetch(`${API_BASE_URL}/api/auth/status`);
  if (!res.ok) throw new Error("Impossible de vérifier l'authentification.");
  return res.json();
}

export async function login(email: string, password: string): Promise<{ user: AuthUser; access_token: string; auth_disabled: boolean }> {
  const res = await fetch(`${API_BASE_URL}/api/auth/login`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, password }),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(data?.detail || "Connexion impossible.");
  }
  return data;
}

export async function fetchMe(): Promise<AuthUser | null> {
  const token = getToken();
  if (!token) return null;
  const res = await fetch(`${API_BASE_URL}/api/auth/me`, {
    headers: { Authorization: `Bearer ${token}` },
  });
  if (!res.ok) return null;
  const data = await res.json();
  return (data?.user as AuthUser) ?? null;
}

export function canWrite(role: Role | undefined): boolean {
  return role === "admin" || role === "commercial";
}

export function isAdmin(role: Role | undefined): boolean {
  return role === "admin";
}
