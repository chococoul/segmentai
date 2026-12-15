#!/bin/sh
# Démarrage de l'API en production.
#
# 1. attend PostgreSQL (Neon peut mettre quelques secondes à répondre) ;
# 2. applique le schéma et, si SEED_DEMO=1, sème le jeu de démonstration ;
# 3. lance uvicorn sur le port fourni par l'hébergeur.
set -e

python scripts/wait_for_db.py

if [ "${SEED_DEMO:-0}" = "1" ]; then
  echo "SEED_DEMO=1 : initialisation du jeu de démonstration…"
  # --reset rend le démarrage idempotent : un redémarrage du conteneur
  # reconstruit toujours le même portefeuille fictif.
  python scripts/seed_demo.py --reset --yes
fi

exec uvicorn app.main:app \
  --host 0.0.0.0 \
  --port "${PORT:-8000}" \
  --proxy-headers \
  --forwarded-allow-ips "*"
