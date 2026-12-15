"""Attend que la base PostgreSQL réponde avant de démarrer l'API.

Render (et la plupart des hébergeurs) démarre le conteneur et la base en
parallèle. Sans cette attente, `uvicorn` tombe sur un refus de connexion au
premier démarrage. Le script échoue au bout de 60 s avec un message clair.

Usage : python scripts/wait_for_db.py
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import text  # noqa: E402

from app.database import engine  # noqa: E402


def main() -> int:
    limite = 60
    debut = time.time()
    derniere_erreur = ""

    while time.time() - debut < limite:
        try:
            with engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            print("Base de données prête.")
            return 0
        except Exception as exc:  # noqa: BLE001 - on réessaie, on ne masque pas
            derniere_erreur = str(exc).splitlines()[0][:160]
            print(f"Base indisponible, nouvelle tentative… ({derniere_erreur})")
            time.sleep(2)

    print(f"Base injoignable après {limite}s : {derniere_erreur}")
    print("Vérifiez DATABASE_URL (Neon : ajoutez ?sslmode=require).")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
