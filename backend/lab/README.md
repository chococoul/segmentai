# `backend/lab/` — archive des sondes d'exploration

Scripts de travail **en lecture seule**, conservés pour trace. Aucun module de
`backend/app/` ne les importe et ils ne participent à aucune logique métier :
l'API, le scoring (`client_score.py`) et les vues SQL fonctionnent sans eux.

Seule exception : le **laboratoire Big Data** (`lab/bigdata/`), qui écrit ses
propres artefacts (Parquet, JSON de résultats) et une table de travail
PostgreSQL. Il est décrit en fin de document.

## Origine

Sondes écrites le 03/11/2026 pendant l'exploration d'un modèle de churn
supervisé (voir `docs/churn-model-validation.md`). Chacune répond à une
question de schéma ou de volumétrie ; aucune n'écrit en base.

## Utilisation

Depuis `backend/`, pour que le paquet `app` soit importable :

```powershell
.venv\Scripts\python.exe -m lab.probe_schema
.venv\Scripts\python.exe -m lab.probe_gaps
```

`probe_churn_data.py` lit `churn_model.pkl` par chemin relatif : le lancer
depuis `backend/`.

## Contenu

| Script | Question posée |
|---|---|
| `probe_churn_data.py` | Données disponibles pour un modèle de churn : volumes d'archive, organisations avec ≥ 3 publications, densité des silences, contenu du CRM, features du modèle existant. |
| `probe_gaps.py` | Distribution des écarts entre deux publications ; volumétrie des snapshots d'entraînement (label churn à 180 jours). |
| `probe_schema.py` | Colonnes et types des tables d'archive et du CRM ; couverture offres vs appels d'offres. |
| `probe_action_date.py` | Type exact de `action_date`, contenu du journal de réactivation, tables de publications existantes. |
| `probe_publications_active.py` | `publications` (actives) vs `publications_archive` : volumes, bornes, chevauchement par `reference_id`. |
| `probe_vues.py` | Définitions SQL des vues `client_*` et dernière date par source. |
| `probe_tenders_actifs.py` | Table `tenders` : colonnes, volume, activité des 6 derniers mois. |
| `probe_dedup.py` | Impact de chaque règle de dédoublonnage sur le journal, titres vides, structure des silences. |

## Laboratoire Big Data (`lab/bigdata/`)

Trois expériences mesurées sur les 18 285 fiches réelles, avec un rapport
détaillé dans `docs/laboratoire-bigdata.md`.

| Script | Question | Sortie |
|---|---|---|
| `dataset.py` | Exporte le corpus commun en Parquet (base, amplifié uniforme, amplifié + clé chaude) | `data/lab/*.parquet` (ignoré par git) |
| `amdahl.py` | Quelle accélération réelle, et quelle part reste séquentielle ? | `results/amdahl.json` |
| `skew.py` | Que coûte une clé qui concentre 66 % des lignes, et le salting le répare-t-il ? | `results/skew.json` |
| `tp_engines.py` | T(1)/T(P) sur la même requête : PostgreSQL vs DuckDB vs Spark | `results/tp_engines.json` |

Utilisation, depuis `backend/` :

```powershell
.venv\Scripts\python.exe -m lab.bigdata.amdahl
.venv\Scripts\python.exe -m lab.bigdata.skew
.venv\Scripts\python.exe -m lab.bigdata.tp_engines
```

L'expérience 3 crée une table de travail `public.lab_bigdata_events` dans la
base applicative (rechargée si le volume change) :

```sql
drop table if exists public.lab_bigdata_events;
```

## Portée

Ces fichiers ne sont pas du code produit : ils ne sont ni testés, ni maintenus.
Le lot churn (`churn_ai.py`, `validate_churn_ia.py`, `smoke_churn.py`,
`explore_labels.py`, `cleanup_test_note.py` et l'artefact local
`churn_model_ia.pkl`) est archivé dans `backend/lab/churn/`. Il n'est pas
branché dans l'API, qui utilise l'heuristique `churn_probability()` de
`client_score.py`.
