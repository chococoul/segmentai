# `backend/lab/churn/` — expérimentation churn archivée

Lot d'exploration du 03/11/2026 visant à remplacer l'heuristique
`predicted_churn` par un modèle supervisé entraîné sur des silences observés.
**Il n'est pas branché dans l'API** : `client_score.py` continue d'utiliser
`churn_probability()`. Le rapport de validation est dans
`docs/churn-model-validation.md`.

## Contenu

| Fichier | Rôle |
|---|---|
| `churn_ai.py` | Features, entraînement, prédiction et facteurs contributifs. |
| `validate_churn_ia.py` | Rapport exécutable : labels, métriques, calibration, limites. |
| `smoke_churn.py` | Vérification d'inférence sur quelques comptes, sans réentraînement. |
| `explore_labels.py` | Étude de faisabilité des labels (lecture seule). |
| `cleanup_test_note.py` | Suppression ponctuelle de la note de test `id=2` (écrit en base). |
| `churn_model_ia.pkl` | Artefact entraîné (~10 Mo), **non versionné** (`*.pkl`). |

## Utilisation

Depuis `backend/`, pour que `app` et `client_score` soient importables :

```powershell
.venv\Scripts\python.exe -m lab.churn.smoke_churn
.venv\Scripts\python.exe -m lab.churn.validate_churn_ia
```

## Portée

Code expérimental, non testé, non maintenu. Conservé pour répondre à une
question précise (« peut-on prédire le churn sur des faits observés ? ») sans
polluer le chemin d'exécution. Le `.pkl` est local : le cloner sur une autre
machine ne suffit pas à rejouer les prédictions, il faut réentraîner.
