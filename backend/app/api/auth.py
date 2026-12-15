from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import text

from app.auth import (
    ROLE_ADMIN,
    ROLES,
    create_access_token,
    get_current_user,
    hash_password,
    require_roles,
    verify_password,
)
from app.config import AUTH_DISABLED
from app.database import engine

router = APIRouter(tags=["auth"])


class LoginRequest(BaseModel):
    email: str
    password: str


class CreateUserRequest(BaseModel):
    email: str
    nom: str = ""
    role: str = "lecture"
    password: str = Field(min_length=8)
    active: bool = True


class UpdateUserRequest(BaseModel):
    nom: str | None = None
    role: str | None = None
    active: bool | None = None
    password: str | None = Field(default=None, min_length=8)


class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: str = Field(min_length=8)


def _public_user(row: dict) -> dict:
    return {
        "id": int(row["id"]),
        "email": row["email"],
        "nom": row.get("nom") or "",
        "role": row["role"],
        "active": bool(row["active"]),
        "created_at": row.get("created_at").isoformat() if row.get("created_at") else None,
        "last_login_at": row.get("last_login_at").isoformat() if row.get("last_login_at") else None,
    }


@router.get("/status")
def auth_status():
    return {"auth_disabled": AUTH_DISABLED}


@router.post("/login")
def login(payload: LoginRequest):
    if AUTH_DISABLED:
        return {
            "access_token": "",
            "token_type": "none",
            "user": {
                "id": 0,
                "email": "demo@segmentai.local",
                "nom": "Démo",
                "role": "lecture",
                "active": True,
            },
            "auth_disabled": True,
        }

    email = payload.email.strip().lower()
    query = text(
        """
        SELECT id, email, nom, role, active, password_hash
        FROM users
        WHERE lower(email) = :email
        LIMIT 1
        """
    )
    with engine.connect() as conn:
        row = conn.execute(query, {"email": email}).mappings().first()

    if not row or not row["active"] or not verify_password(payload.password, row["password_hash"]):
        raise HTTPException(status_code=401, detail="Email ou mot de passe incorrect.")

    with engine.begin() as conn:
        conn.execute(text("UPDATE users SET last_login_at = now() WHERE id = :id"), {"id": row["id"]})

    user = {
        "id": int(row["id"]),
        "email": row["email"],
        "nom": row.get("nom") or "",
        "role": row["role"],
        "active": bool(row["active"]),
    }
    token = create_access_token(user)
    return {"access_token": token, "token_type": "bearer", "user": user, "auth_disabled": False}


@router.get("/me")
def me(request: Request):
    user = get_current_user(request)
    if user.get("auth_disabled"):
        return {"user": user, "auth_disabled": True}

    # renvoyer l'état frais depuis la DB
    with engine.connect() as conn:
        row = conn.execute(
            text("SELECT id, email, nom, role, active, created_at, last_login_at FROM users WHERE id = :id"),
            {"id": user["id"]},
        ).mappings().first()
    if not row or not row["active"]:
        raise HTTPException(status_code=401, detail="Compte désactivé ou introuvable.")
    return {"user": _public_user(dict(row)), "auth_disabled": False}


@router.get("/users")
def list_users(_: dict = Depends(require_roles(ROLE_ADMIN))):
    if AUTH_DISABLED:
        raise HTTPException(status_code=409, detail="Gestion des utilisateurs désactivée en mode démo.")
    with engine.connect() as conn:
        rows = conn.execute(
            text(
                """
                SELECT id, email, nom, role, active, created_at, last_login_at
                FROM users
                ORDER BY created_at DESC, id DESC
                """
            )
        ).mappings().all()
    return {"users": [_public_user(dict(r)) for r in rows]}


@router.post("/users", status_code=201)
def create_user(payload: CreateUserRequest, _: dict = Depends(require_roles(ROLE_ADMIN))):
    if AUTH_DISABLED:
        raise HTTPException(status_code=409, detail="Gestion des utilisateurs désactivée en mode démo.")

    email = payload.email.strip().lower()
    role = payload.role.strip().lower()
    if role not in ROLES:
        raise HTTPException(status_code=400, detail="Rôle invalide.")
    if not email or "@" not in email:
        raise HTTPException(status_code=400, detail="Email invalide.")

    password_hash = hash_password(payload.password)
    query = text(
        """
        INSERT INTO users (email, nom, role, password_hash, active)
        VALUES (:email, :nom, :role, :password_hash, :active)
        RETURNING id, email, nom, role, active, created_at, last_login_at
        """
    )
    try:
        with engine.begin() as conn:
            row = conn.execute(
                query,
                {
                    "email": email,
                    "nom": payload.nom.strip(),
                    "role": role,
                    "password_hash": password_hash,
                    "active": payload.active,
                },
            ).mappings().one()
    except Exception as exc:
        if "users_email_unique" in str(exc) or "duplicate key" in str(exc).lower():
            raise HTTPException(status_code=409, detail="Un utilisateur avec cet email existe déjà.") from None
        raise

    return {"user": _public_user(dict(row))}


@router.patch("/users/{user_id}")
def update_user(user_id: int, payload: UpdateUserRequest, current: dict = Depends(require_roles(ROLE_ADMIN))):
    if AUTH_DISABLED:
        raise HTTPException(status_code=409, detail="Gestion des utilisateurs désactivée en mode démo.")

    updates: dict[str, object] = {"id": user_id}
    sets: list[str] = []

    if payload.nom is not None:
        sets.append("nom = :nom")
        updates["nom"] = payload.nom.strip()
    if payload.role is not None:
        role = payload.role.strip().lower()
        if role not in ROLES:
            raise HTTPException(status_code=400, detail="Rôle invalide.")
        if user_id == current["id"] and role != ROLE_ADMIN:
            raise HTTPException(status_code=400, detail="Vous ne pouvez pas retirer votre propre rôle admin.")
        sets.append("role = :role")
        updates["role"] = role
    if payload.active is not None:
        if user_id == current["id"] and not payload.active:
            raise HTTPException(status_code=400, detail="Vous ne pouvez pas désactiver votre propre compte.")
        sets.append("active = :active")
        updates["active"] = payload.active
    if payload.password is not None:
        sets.append("password_hash = :password_hash")
        updates["password_hash"] = hash_password(payload.password)

    if not sets:
        raise HTTPException(status_code=400, detail="Aucune modification fournie.")

    query = text(
        f"""
        UPDATE users
        SET {', '.join(sets)}
        WHERE id = :id
        RETURNING id, email, nom, role, active, created_at, last_login_at
        """
    )
    with engine.begin() as conn:
        row = conn.execute(query, updates).mappings().first()
    if not row:
        raise HTTPException(status_code=404, detail="Utilisateur introuvable.")
    return {"user": _public_user(dict(row))}


@router.post("/change-password")
def change_password(payload: ChangePasswordRequest, request: Request):
    if AUTH_DISABLED:
        raise HTTPException(status_code=409, detail="Authentification désactivée en mode démo.")

    current = get_current_user(request)
    with engine.connect() as conn:
        row = conn.execute(
            text("SELECT id, password_hash FROM users WHERE id = :id"),
            {"id": current["id"]},
        ).mappings().first()
    if not row or not verify_password(payload.current_password, row["password_hash"]):
        raise HTTPException(status_code=401, detail="Mot de passe actuel incorrect.")

    with engine.begin() as conn:
        conn.execute(
            text("UPDATE users SET password_hash = :ph WHERE id = :id"),
            {"ph": hash_password(payload.new_password), "id": current["id"]},
        )
    return {"ok": True}
