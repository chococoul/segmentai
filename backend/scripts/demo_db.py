"""Crée une base de test vierge (ou la supprime) à partir de DATABASE_URL.

    python scripts/demo_db.py create segmentai_demo_test
    python scripts/demo_db.py drop   segmentai_demo_test

Sert à valider le schéma et le jeu de démonstration sans toucher à la base
de travail.
"""

from __future__ import annotations

import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import create_engine, text  # noqa: E402
from sqlalchemy.engine import make_url  # noqa: E402

from app.config import DATABASE_URL  # noqa: E402


def admin_engine():
    url = make_url(DATABASE_URL)
    admin_url = url.set(database="postgres")
    return create_engine(admin_url, isolation_level="AUTOCOMMIT"), url


def main() -> int:
    if len(sys.argv) != 3 or sys.argv[1] not in ("create", "drop"):
        print(__doc__)
        return 2

    action, name = sys.argv[1], sys.argv[2]
    engine, url = admin_engine()
    with engine.connect() as conn:
        exists = conn.execute(
            text("SELECT 1 FROM pg_database WHERE datname = :n"), {"n": name}
        ).scalar()
        if action == "create":
            if exists:
                print(f"La base {name} existe déjà.")
                return 1
            conn.execute(text(f'CREATE DATABASE "{name}"'))
            print(f"Base créée : {name}")
        else:
            if not exists:
                print(f"La base {name} n'existe pas.")
                return 1
            conn.execute(text(f'DROP DATABASE "{name}" WITH (FORCE)'))
            print(f"Base supprimée : {name}")

    print("URL cible :")
    print(url.set(database=name).render_as_string(hide_password=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
