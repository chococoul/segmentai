# Jeux de démonstration — e-commerce et cabinet (phase 3)

> Objectif : prouver que le moteur de scoring n'est pas codé pour Malibaara.
> **Aucun code métier n'est ajouté** : seuls les événements, les variables et
> les seuils changent, dans `backend/config/verticals/`.

## Commande

```powershell
cd backend
.\.venv\Scripts\python.exe -m pipeline.cli demo
```

La commande enchaîne tout :

1. génération des deux jeux (`data/demo/ecommerce.jsonl`, `cabinet.jsonl`) ;
2. réinitialisation du bronze **de ces deux tenants uniquement** ;
3. ingestion dans le lac (`source=events`) ;
4. `dbt run` + `dbt test` ;
5. scoring de tous les tenants dans `main_gold.mart_retention`.

| Option | Effet |
|---|---|
| `--tenant ecommerce` / `--tenant cabinet` | ne générer qu'un jeu |
| `--date 2026-12-01` | date de référence (défaut : aujourd'hui) |
| `--seed 42` | graine du générateur (même graine = mêmes lignes) |
| `--keep` | conserver le bronze existant au lieu de le réinitialiser |
| `--no-score` | générer seulement, sans enchaîner dbt et le scoring |

## Données générées (01/12/2026)

| Tenant | Clients | Événements | Détail |
|---|---:|---:|---|
| `ecommerce` | 13 | 302 | 248 commandes, 28 remboursements, 26 paniers abandonnés |
| `cabinet` | 14 | 267 | 235 rendez-vous honorés, 32 absences |

Chaque jeu couvre les cas de gestion attendus : fidèle, régulier, occasionnel,
à risque, dormant, perdu (fermeture automatique), nouveau, et un compte à fort
taux de retour / d'absence.

Les dates sont générées **relativement à la date de référence** : la récence,
le rythme médian et la rupture de rythme restent lisibles quelle que soit la
date de la démonstration.

## Résultat du scoring

| Tenant | VIP | Fidèle | À risque | À reconquérir |
|---|---:|---:|---:|---:|
| `ecommerce` | 4 | 7 | 1 | 1 |
| `cabinet` | 5 | 7 | 1 | 1 |

Exemples représentatifs :

| Tenant | Client | Segment | Priorité | Churn | Récence | Fréquence |
|---|---|---|---|---:|---:|---:|
| e-commerce | Faso Market | VIP | Faible | 5 | 2 j | 50 |
| e-commerce | Kènè Boutique | À risque | Haute | 70 | 60 j | 8 |
| e-commerce | Petit Comptoir | À reconquérir | Critique | 90 | 130 j | 3 |
| cabinet | Cabinet Santé Plus | VIP | Faible | 5 | 2 j | 40 |
| cabinet | Laboratoire Baguineda | À risque | Haute | 70 | 100 j | 8 |
| cabinet | Cabinet Oublié | À reconquérir | Critique | 90 | 140 j | 2 |

Les dormants gardent un **segment de valeur élevé** (VIP/Fidèle) mais passent
en priorité **Critique** : c'est la distinction volontaire entre segment RFM
(valeur) et priorité (risque de récence).

## Ce que la démonstration valide

- Le même `scoring_engine.py` produit les deux résultats.
- Les variables diffèrent : `refund_rate` pour l'e-commerce, `no_show_rate`
  pour le cabinet.
- Les seuils diffèrent : récence 15/45/90 j contre 30/90/180 j, dormance 60 j
  contre 90 j, plafond de churn 120 j contre 180 j.
- Aucune colonne ni table spécifique à un secteur : le schéma reste
  `party` / `event` / `contract` / `loss`.

## Limites

- Données **synthétiques** : les montants sont des ordres de grandeur en FCFA,
  pas des chiffres réels.
- Pas de contrats ni de pertes déclarées pour ces tenants : les colonnes
  `has_contract` / `is_lost` restent à faux.
- Le scoring est écrit dans DuckDB (`main_gold.mart_retention`). Pour le
  publier dans PostgreSQL, lancer `python -m pipeline.cli export all`.
- `dbt` calcule la récence avec `current_date` : une démonstration rejouée
  avec une `--date` ancienne reste cohérente dans les données, mais la
  récence affichée sera décalée.

## Vérification

```powershell
.\.venv\Scripts\python.exe -m pipeline.cli demo --tenant cabinet
# dbt : 36 tests au vert, 27 parties scorées (13 e-commerce + 14 cabinet)
```
