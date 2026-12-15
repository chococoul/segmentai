import axios from "axios";

const DEFAULT_API_URL = "http://127.0.0.1:8000";

/** Base URL of the FastAPI backend (`VITE_API_URL`, defaults to localhost). */
export const API_BASE_URL = (import.meta.env.VITE_API_URL ?? DEFAULT_API_URL)
  .replace(/\/+$/, "");

const WRITE_API_KEY: string = import.meta.env.VITE_WRITE_API_KEY ?? "";
const TOKEN_KEY = "segmentai_token";

/** Builds an absolute backend URL from a path such as `/api/dashboard`. */
export function apiUrl(path: string): string {
  return `${API_BASE_URL}${path.startsWith("/") ? path : `/${path}`}`;
}

/**
 * Installe les en-têtes globaux axios (clé d'écriture démo + token JWT).
 * À appeler une fois depuis `main.tsx`.
 */
export function installApiAuth(): void {
  axios.interceptors.request.use((config) => {
    config.headers = config.headers ?? {};
    if (WRITE_API_KEY) {
      config.headers["X-API-Key"] = WRITE_API_KEY;
    }
    const token = localStorage.getItem(TOKEN_KEY) ?? "";
    if (token) {
      config.headers["Authorization"] = `Bearer ${token}`;
    } else {
      delete config.headers["Authorization"];
    }
    return config;
  });

  axios.interceptors.response.use(
    (response) => response,
    (error) => {
      const status = error?.response?.status;
      const url = String(error?.config?.url ?? "");
      const onLoginPage = window.location.pathname === "/login";
      if (status === 401 && !onLoginPage && !url.includes("/api/auth/login")) {
        localStorage.removeItem(TOKEN_KEY);
        localStorage.removeItem("segmentai_user");
        window.location.href = "/login";
      }
      return Promise.reject(error);
    },
  );
}

/** Compat: ancien nom. */
export function installWriteKey(): void {
  installApiAuth();
}
