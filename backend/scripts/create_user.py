"""Crée ou met à jour un utilisateur (version interne).

Usage:
    python scripts/create_user.py --email admin@example.com --nom "Admin" --role admin --password "..."

Le mot de passe est haché (bcrypt) avant stockage. Ne pas mettre de mot de
passe en clair dans des fichiers versionnés.
"""

from __future__ import annotations

import argparse
import getpass
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from dotenv import load_dotenv
from sqlalchemy import create_engine, text

from app.auth import ROLES, hash_password

load_dotenv(Path(__file__).resolve().parents[1] / ".env")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--email", required=True)
    parser.add_argument("--nom", default="")
    parser.add_argument("--role", default="admin", choices=sorted(ROLES))
    parser.add_argument("--password", default=os.getenv("NEW_USER_PASSWORD"))
    parser.add_argument("--update", action="store_true", help="met à jour le mot de passe/rôle si l'utilisateur existe")
    args = parser.parse_args()

    email = args.email.strip().lower()
    password = args.password or getpass.getpass("Mot de passe : ")
    if len(password) < 8:
        print("Erreur : le mot de passe doit faire au moins 8 caractères.", file=sys.stderr)
        return 2

    db_url = os.environ["DATABASE_URL"]
    engine = create_engine(db_url, future=True)
    password_hash = hash_password(password)

    with engine.begin() as conn:
        conn.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS users (
                    id              bigserial PRIMARY KEY,
                    email           text NOT NULL,
                    nom             text NOT NULL DEFAULT '',
                    role            text NOT NULL DEFAULT 'lecture',
                    password_hash   text NOT NULL,
                    active          boolean NOT NULL DEFAULT true,
                    created_at      timestamp NOT NULL DEFAULT now(),
                    last_login_at   timestamp,
                    CONSTRAINT users_email_unique UNIQUE (email),
                    CONSTRAINT users_role_check CHECK (role IN ('admin', 'commercial', 'lecture'))
                )
                """
            )
        )
        existing = conn.execute(
            text("SELECT id FROM users WHERE lower(email) = :email"),
            {"email": email},
        ).first()

        if existing and not args.update:
            print(f"Utilisateur déjà existant (id={existing.id}). Utilise --update pour le modifier.", file=sys.stderr)
            return 1

        if existing:
            conn.execute(
                text(
                    """
                    UPDATE users
                    SET nom = :nom, role = :role, password_hash = :password_hash, active = true
                    WHERE lower(email) = :email
                    """
                ),
                {"email": email, "nom": args.nom.strip(), "role": args.role, "password_hash": password_hash},
            )
            print(f"Utilisateur mis à jour : {email} ({args.role})")
        else:
            row = conn.execute(
                text(
                    """
                    INSERT INTO users (email, nom, role, password_hash, active)
                    VALUES (:email, :nom, :role, :password_hash, true)
                    RETURNING id
                    """
                ),
                {"email": email, "nom": args.nom.strip(), "role": args.role, "password_hash": password_hash},
            ).one()
            print(f"Utilisateur créé : {email} ({args.role}, id={row.id})")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
