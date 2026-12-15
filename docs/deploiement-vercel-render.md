# Déploiement — Vercel (front) + Render (API) + Neon (PostgreSQL)

Ce document décrit l'instance **publique de démonstration** : données
synthétiques, lecture seule, aucune donnée client réelle.

```
Navigateur
   │
   ▼
Vercel  ──  frontend/ (React + Vite, statique)
   │  VITE_API_URL
   ▼
Render  ──  backend/ (FastAPI, image Docker)
   │  DATABASE_URL
   ▼
Neon    ──  PostgreSQL 16 (schéma + vues + jeu de démonstration)
```

## Pourquoi pas tout sur Vercel ?

Le front est statique : Vercel est idéal. L'API, elle, a besoin de pandas,
d'une connexion PostgreSQL persistante et d'un temps de démarrage supérieur
aux limites des fonctions serverless. Un service Docker sur Render reste
simple, gratuit, et garde le comportement de l'application local.

## 1. Base de données (Neon)

1. Créer un projet, région `eu-central-1` (Francfort).
2. Copier la chaîne de connexion (`?sslmode=require` est obligatoire).
3. Ne pas créer de tables à la main : le conteneur les crée au démarrage.

## 2. API (Render)

Le dépôt contient `render.yaml` : *New → Blueprint* suffit.

| Variable | Valeur |
|---|---|
| `DATABASE_URL` | chaîne Neon |
| `CORS_ORIGINS` | `https://<projet>.vercel.app,http://localhost:5180` |
| `WRITE_API_KEY` | vide (lecture seule) |
| `SEED_DEMO` | `1` (rejoue le jeu de démonstration à chaque démarrage) |

Le démarrage exécute, dans l'ordre :

1. `scripts/wait_for_db.py` — attend PostgreSQL ;
2. `scripts/seed_demo.py --reset --yes` — applique `schema/01_base.sql`,
   `schema/02_views.sql`, puis insère 63 organisations fictives ;
3. `uvicorn app.main:app` sur `$PORT`.

## 3. Frontend (Vercel)

Importer le dépôt, puis :

- **Root Directory** : `frontend`
- Framework : Vite
- Variables :

| Variable | Valeur |
|---|---|
| `VITE_API_URL` | URL Render, sans slash final |
| `VITE_DEMO_MODE` | `1` |
| `VITE_WRITE_API_KEY` | vide |

`frontend/vercel.json` gère les réécritures SPA (les routes `/pilotage`,
`/contrats`… doivent renvoyer `index.html`) et le cache des assets.

## 4. Vérifications

Instance en ligne :

- front : <https://segmentai-wine.vercel.app>
- API : <https://segmentai-api.onrender.com/docs>

```bash
curl https://segmentai-api.onrender.com/health
# {"status":"healthy"}

curl https://segmentai-api.onrender.com/api/dashboard
# {"organisations":19,...}
```

Puis, dans le navigateur : KPI non vides, badge « Démonstration publique »
dans la barre latérale, `/pilotage` et `/contrats` alimentés.

## Limites connues du plan gratuit

- **Render** : le service s'endort après 15 min d'inactivité ; le premier
  appel suivant prend 30 à 60 s. Un ping périodique (cron GitHub Actions)
  supprime la gêne pour un lien envoyé à un recruteur.
- **Neon** : 0,5 Go de stockage, suffisant pour le jeu de démonstration
  (~1 200 événements).
- **Écritures** : `WRITE_API_KEY` vide ⇒ l'API refuse tout `POST`/`PATCH`
  (comportement volontaire, « fail closed »). Les boutons de création
  renvoient une erreur : c'est attendu sur la démo.

## Régénérer le jeu de démonstration

```powershell
cd backend
.\.venv\Scripts\python.exe scripts\seed_demo.py --reset --yes
```

Options : `--seed 42` (déterminisme), `--reset` (remplace les données
existantes), `--yes` (confirmation).

## Passer d'une démo à une instance privée

1. Renseigner `WRITE_API_KEY` côté API **et** `VITE_WRITE_API_KEY` côté front
   (même valeur).
2. Mettre `SEED_DEMO=0`.
3. Restaurer la base réelle avec `python -m pipeline.cli restore` (voir
   `backend/pipeline/`).

## Coût

0 € : Render Free + Neon Free + Vercel Hobby. Le seul compromis est le
réveil à froid de l'API.
