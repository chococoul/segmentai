import axios from "axios";

const DEFAULT_API_URL = "http://127.0.0.1:8000";

/** Base URL of the FastAPI backend (`VITE_API_URL`, defaults to localhost). */
export const API_BASE_URL = (import.meta.env.VITE_API_URL ?? DEFAULT_API_URL)
  .replace(/\/+$/, "");

const WRITE_API_KEY: string = import.meta.env.VITE_WRITE_API_KEY ?? "";

/** Builds an absolute backend URL from a path such as `/api/dashboard`. */
export function apiUrl(path: string): string {
  return `${API_BASE_URL}${path.startsWith("/") ? path : `/${path}`}`;
}

/**
 * Sends the write key on every axios request.
 *
 * The backend rejects any `POST`/`PUT`/`PATCH`/`DELETE` under `/api` without a
 * valid `X-API-Key` header. Call this once, from `main.tsx`.
 *
 * Note: this key is compiled into the bundle, so it is visible to anyone who
 * can load the app. It keeps anonymous callers and scanners out; it is not a
 * substitute for per-user authentication.
 */
export function installWriteKey(): void {
  if (WRITE_API_KEY) {
    axios.defaults.headers.common["X-API-Key"] = WRITE_API_KEY;
  }
}
