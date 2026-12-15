"""Application configuration.

Values come from environment variables, optionally loaded from `backend/.env`
(git-ignored). Nothing sensitive should ever be hardcoded in the source tree.
"""

from __future__ import annotations

import os
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent


def _load_dotenv(path: Path) -> None:
    """Minimal .env loader: KEY=VALUE lines, `#` comments, optional quotes."""
    if not path.is_file():
        return

    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue

        key, _, value = line.partition("=")
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]

        os.environ.setdefault(key.strip(), value)


_load_dotenv(BACKEND_DIR / ".env")


def _split_csv(value: str) -> list[str]:
    return [item.strip() for item in value.split(",") if item.strip()]


DATABASE_URL: str = os.getenv(
    "DATABASE_URL",
    "postgresql://postgres:postgres@localhost:5432/malibaara_insights",
)

N8N_BASE_URL: str = os.getenv("N8N_BASE_URL", "http://localhost:5678").rstrip("/")
N8N_API_KEY: str = os.getenv("N8N_API_KEY", "")

# Comma-separated list of allowed browser origins.
CORS_ORIGINS: list[str] = _split_csv(
    os.getenv(
        "CORS_ORIGINS",
        "http://localhost:5180,http://127.0.0.1:5180",
    )
)

# Shared secret required on every mutating request (`X-API-Key` header).
# Leave empty to refuse all writes: the API fails closed.
WRITE_API_KEY: str = os.getenv("WRITE_API_KEY", "")

# Authentification (version interne). Désactivée par défaut pour rester
# compatible avec la démo publique en lecture seule ; une instance réelle
# doit mettre AUTH_DISABLED=0 et définir JWT_SECRET.
AUTH_DISABLED: bool = os.getenv("AUTH_DISABLED", "1") == "1"
JWT_SECRET: str = os.getenv("JWT_SECRET", "")
JWT_ALGORITHM: str = os.getenv("JWT_ALGORITHM", "HS256")
JWT_EXPIRE_MINUTES: int = int(os.getenv("JWT_EXPIRE_MINUTES", "480"))
