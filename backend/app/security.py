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

from app.config import WRITE_API_KEY

WRITE_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})

# Paths that must stay writable without the key (none today; listed for
# clarity so that a future login endpoint has an obvious place to go).
PUBLIC_WRITE_PATHS: frozenset[str] = frozenset()


class WriteProtectionMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        is_write = request.method in WRITE_METHODS
        is_api = request.url.path.startswith("/api")
        is_public = request.url.path in PUBLIC_WRITE_PATHS

        if is_write and is_api and not is_public:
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
