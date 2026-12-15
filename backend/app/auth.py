"""Authentification JWT pour la version interne.

- Les mots de passe sont hachés (bcrypt), jamais stockés en clair.
- Le token JWT est signé côté serveur (JWT_SECRET).
- Le contrôle d'accès est appliqué côté API (pas seulement côté front).

Quand AUTH_DISABLED=1 (démo publique), l'authentification est désactivée et
les requêtes sont traitées comme un utilisateur de démonstration en lecture.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

import bcrypt
import jwt
from fastapi import Depends, HTTPException, Request
from sqlalchemy import text

from app.config import AUTH_DISABLED, JWT_ALGORITHM, JWT_EXPIRE_MINUTES, JWT_SECRET
from app.database import engine

ROLE_LECTURE = "lecture"
ROLE_COMMERCIAL = "commercial"
ROLE_ADMIN = "admin"
ROLES = {ROLE_LECTURE, ROLE_COMMERCIAL, ROLE_ADMIN}

# Rôle de démonstration : accès lecture seule, aucune identité réelle.
DEMO_USER = {
    "id": 0,
    "email": "demo@segmentai.local",
    "nom": "Démo",
    "role": ROLE_LECTURE,
    "active": True,
    "auth_disabled": True,
}


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except Exception:
        return False


def _require_secret() -> str:
    if not JWT_SECRET:
        raise HTTPException(
            status_code=503,
            detail="Authentification indisponible : JWT_SECRET n'est pas configuré.",
        )
    return JWT_SECRET


def create_access_token(user: dict[str, Any]) -> str:
    secret = _require_secret()
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user["id"]),
        "email": user["email"],
        "role": user["role"],
        "nom": user.get("nom", ""),
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=JWT_EXPIRE_MINUTES)).timestamp()),
    }
    return jwt.encode(payload, secret, algorithm=JWT_ALGORITHM)


def decode_access_token(token: str) -> dict[str, Any]:
    secret = _require_secret()
    try:
        return jwt.decode(token, secret, algorithms=[JWT_ALGORITHM])
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Session expirée. Reconnectez-vous.") from None
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=401, detail="Jeton d'authentification invalide.") from None


def _fetch_user_by_id(user_id: int) -> dict[str, Any] | None:
    query = text(
        """
        SELECT id, email, nom, role, active
        FROM users
        WHERE id = :id
        LIMIT 1
        """
    )
    with engine.connect() as conn:
        row = conn.execute(query, {"id": user_id}).mappings().first()
    return dict(row) if row else None


def _bearer_token(request: Request) -> str | None:
    header = request.headers.get("Authorization", "")
    if not header:
        return None
    prefix = "Bearer "
    if not header.startswith(prefix):
        return None
    token = header[len(prefix):].strip()
    return token or None


def get_current_user(request: Request) -> dict[str, Any]:
    """Utilisateur courant (ou utilisateur démo si AUTH_DISABLED=1)."""
    if AUTH_DISABLED:
        return dict(DEMO_USER)

    token = _bearer_token(request)
    if not token:
        raise HTTPException(status_code=401, detail="Authentification requise.")

    payload = decode_access_token(token)
    try:
        user_id = int(payload.get("sub", ""))
    except (TypeError, ValueError):
        raise HTTPException(status_code=401, detail="Jeton d'authentification invalide.") from None

    user = _fetch_user_by_id(user_id)
    if not user or not user.get("active"):
        raise HTTPException(status_code=401, detail="Compte désactivé ou introuvable.")

    return {
        "id": int(user["id"]),
        "email": user["email"],
        "nom": user.get("nom") or "",
        "role": user["role"],
        "active": bool(user["active"]),
        "auth_disabled": False,
    }


def require_roles(*roles: str):
    """Dépendance FastAPI : autorise uniquement les rôles donnés."""
    allowed = set(roles)

    def dependency(request: Request) -> dict[str, Any]:
        user = get_current_user(request)
        if AUTH_DISABLED:
            # En mode démo, pas d'auth : les écritures restent bloquées par
            # WriteProtectionMiddleware / WRITE_API_KEY.
            return user
        if user["role"] not in allowed:
            raise HTTPException(status_code=403, detail="Accès refusé pour ce rôle.")
        return user

    return dependency


def require_auth(request: Request) -> dict[str, Any]:
    """Dépendance FastAPI : utilisateur connecté (tout rôle)."""
    return get_current_user(request)
