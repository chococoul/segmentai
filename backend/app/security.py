"""Write protection for the API.

Every mutating request (`POST`, `PUT`, `PATCH`, `DELETE`) under `/api` must
carry a valid `X-API-Key` header. The key lives in `backend/.env`
(`WRITE_API_KEY`); when it is empty the API **fails closed** and refuses every
write.

What this protects against
--------------------------
* Anonymous requests from any other machine or origin.
* Crawlers and scanners hitting `/api/sync` or the insert endpoints.
* Accidental writes from a second application on the same host.

What this does NOT protect against
----------------------------------
* A user who has the frontend bundle: `VITE_WRITE_API_KEY` is compiled into
  the JavaScript, so it is readable in the browser. This is a control on
  *reachability*, not user authentication. Per-user accounts and sessions
  remain the real fix; see `docs/audit-and-dashlite.md`.
"""

from __future__ import annotations

import hmac

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse

from app.config import AUTH_DISABLED, WRITE_API_KEY

WRITE_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})

# Paths that must stay writable without the key (none today; listed for
# clarity so that a future login endpoint has an obvious place to go).
PUBLIC_WRITE_PATHS: frozenset[str] = frozenset()

# Routes accessibles sans jeton (login, santé, doc).
PUBLIC_AUTH_PATHS: frozenset[str] = frozenset(
    {
        "/",
        "/health",
        "/favicon.ico",
        "/favicon.svg",
        "/api/auth/login",
        "/api/auth/status",
        "/openapi.json",
        "/docs",
        "/redoc",
    }
)


class WriteProtectionMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        is_write = request.method in WRITE_METHODS
        is_api = request.url.path.startswith("/api")
        is_public = request.url.path in PUBLIC_WRITE_PATHS

        # Quand l'authentification est active, les droits sont gérés par JWT+rôles.
        # Le garde X-API-Key reste utilisé en mode démo (AUTH_DISABLED=1).
        if AUTH_DISABLED and is_write and is_api and not is_public:
            if not WRITE_API_KEY:
                return JSONResponse(
                    status_code=503,
                    content={
                        "detail": (
                            "Écriture désactivée : WRITE_API_KEY n'est pas "
                            "configurée côté serveur."
                        )
                    },
                )

            provided = request.headers.get("X-API-Key", "")
            if not hmac.compare_digest(provided, WRITE_API_KEY):
                return JSONResponse(
                    status_code=401,
                    content={"detail": "Clé d'écriture absente ou invalide."},
                )

        return await call_next(request)


class AuthMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        if AUTH_DISABLED:
            return await call_next(request)

        path = request.url.path
        if request.method == "OPTIONS" or path in PUBLIC_AUTH_PATHS:
            return await call_next(request)
        if not path.startswith("/api"):
            return await call_next(request)

        # Import local pour éviter les imports circulaires au chargement.
        from app.auth import _bearer_token, _fetch_user_by_id, decode_access_token

        token = _bearer_token(request)
        if not token:
            return JSONResponse(status_code=401, content={"detail": "Authentification requise."})

        try:
            payload = decode_access_token(token)
            user_id = int(payload.get("sub", ""))
        except Exception as exc:
            # decode_access_token lève déjà HTTPException; au cas où.
            from fastapi import HTTPException as _HTTPException

            if isinstance(exc, _HTTPException):
                return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})
            return JSONResponse(status_code=401, content={"detail": "Jeton d'authentification invalide."})

        user = _fetch_user_by_id(user_id)
        if not user or not user.get("active"):
            return JSONResponse(status_code=401, content={"detail": "Compte désactivé ou introuvable."})

        request.state.user = {
            "id": int(user["id"]),
            "email": user["email"],
            "nom": user.get("nom") or "",
            "role": user["role"],
            "active": bool(user["active"]),
        }

        # Contrôle global des rôles sur les écritures (filet de sécurité).
        # Les règles fines (admin-only) restent dans les routes.
        if request.method in WRITE_METHODS and path.startswith("/api"):
            if request.state.user["role"] == "lecture":
                return JSONResponse(status_code=403, content={"detail": "Votre rôle ne permet pas de modifier les données."})
            # admin et commercial peuvent écrire (les routes sensibles filtrent ensuite)

        return await call_next(request)
