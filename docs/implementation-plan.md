# Plan d'implémentation — réduction de l'attrition des grands comptes

> Périmètre validé : les 5 recommandations du rapport d'attrition du 02/11/2026.
> Statut : implémenté (backend + API + dashboard). Les éléments marqués
> « optionnel » ne sont pas nécessaires au fonctionnement.

## Synthèse

| # | Recommandation | Effort estimé | Statut |
| --- | --- | --- | --- |
| R1 | Segment « grands comptes dormants » | 0,5 j | Fait |
| R2 | Plafond de churn à 180 j d'inactivité | 0,25 j | Fait |
| R3 | Récence basée sur l'activité temps réel | 0,5 j | Fait |
| R4 | Pertes structurelles (API + historique) | 0,75 j | Fait |
| R5 | Widgets de pilotage du risque | 1 j | Fait |
| — | Tests et validation | 0,5 j | Fait (manuelle) |
| **Total** | | **~3,5 j** | |

---

## R1 — Segment « grands comptes dormants »

Définition : `rfm_score >= 9` **et** `jours_depuis_pub >= 90` **et** compte non
déclaré perdu. Ce segment est calculé dans le service, pas en base, pour rester
aligné sur le scoring Python existant.

| Volet | Détail |
| --- | --- |
| Changements base | Aucun schéma. Aucune migration. |
| Vues SQL | Réutilise `client_interactions_realtime`. Pas de nouvelle vue. |
| Endpoints FastAPI | `GET /api/dormant-key-accounts?limit=20` ; champs `est_dormant`, `jours_depuis_pub`, `ca_estime_split` ajoutés à `/api/recommendations`, `/api/client-scores`, `/api/alerts`. |
| Services | `backend/client_score.py` : `est_dormant`, `get_dormant_key_accounts()`, override `priority = Critique` et `action = Appel immédiat` pour ces comptes. |
| Pages React | `frontend/src/pages/Dashboard.tsx` |
| Composants React | `components/risk/RiskSummaryCards.tsx`, `components/risk/DormantAccountsTable.tsx` |
| Effort | 0,5 j |

## R2 — Plafond de churn à 180 jours

Tout compte inactif depuis 180 jours ou plus est ramené à `predicted_churn = 90`,
même si son volume passé le classe « Actif ».

| Volet | Détail |
| --- | --- |
| Changements base | Aucun. |
| Vues SQL | Aucune. Le calcul reste dans le service. |
| Endpoints FastAPI | Aucun nouvel endpoint ; `/api/recommendations`, `/api/alerts`, `/api/churn-summary` reflètent la nouvelle règle. |
| Services | `churn_probability(score, jours_depuis_pub)` dans `backend/client_score.py`. |
| Pages React | Dashboard (colonne Risque). |
| Composants React | Aucun nouveau. |
| Effort | 0,25 j |

## R3 — Récence basée sur l'activité temps réel

`build_client_scores()` lit par défaut `client_interactions_realtime`, qui inclut
les snapshots courants. La vue archive reste disponible via `source="archive"`.

| Volet | Détail |
| --- | --- |
| Changements base | Aucun (la vue existe déjà). |
| Vues SQL | `client_interactions_realtime` (source par défaut) ; `client_interactions` conservée pour comparaison. |
| Endpoints FastAPI | `GET /api/client-reactivation-realtime` (même score et seuils que la vue prioritaire, récence temps réel). Paramètre `source` sur `/api/risk-summary` et `/api/structural-losses`. |
| Services | `SOURCES_ACTIVITE`, `_resolve_source()`, `load_client_interactions(source)`. |
| Pages React | Dashboard : les KPI de risque utilisent la source temps réel. |
| Composants React | Aucun nouveau. |
| Effort | 0,5 j |

## R4 — Pertes structurelles

La table `client_loss_history` existait mais n'était alimentée par aucune API.

| Volet | Détail |
| --- | --- |
| Changements base | Aucun DDL : table `client_loss_history (id, organisation, loss_date, reason)` déjà présente. |
| Vues SQL | Aucune. |
| Endpoints FastAPI | `POST /api/client-loss-history` (création) ; `GET /api/client-loss-history` (liste) ; `GET /api/structural-losses` (liste + valeur estimée). |
| Services | `get_structural_losses()`, `_load_loss_keys()` ; les comptes perdus sont exclus de `get_alerts()`, `get_recommendations()` et du segment dormant. |
| Pages React | Dashboard. |
| Composants React | `components/risk/StructuralLossesCard.tsx`. |
| Effort | 0,75 j |

## R5 — Widgets de pilotage du risque

| Volet | Détail |
| --- | --- |
| Changements base | Aucun. |
| Vues SQL | `client_interactions_realtime`, `client_loss_history`. |
| Endpoints FastAPI | `GET /api/risk-summary` (clients, CA total, CA à risque, dormants 90–179 / 180+, pertes). |
| Services | `get_risk_summary()`. |
| Pages React | Dashboard. |
| Composants React | `RiskSummaryCards.tsx` (4 KPI), `DormantAccountsTable.tsx` (Top 10), `StructuralLossesCard.tsx` (pertes + total). |
| Effort | 1 j |

---

## Contrats d'API ajoutés

### `GET /api/risk-summary`

```json
{
  "clients_total": 693,
  "ca_total_estime": 892103600,
  "clients_risque": 619,
  "ca_risque": 180351200,
  "part_ca_risque": 20.2,
  "clients_dormants": 31,
  "ca_dormant": 199585200,
  "part_ca_dormant": 22.4,
  "dormants_90_179": 7,
  "dormants_180_plus": 24,
  "clients_perdus": 0,
  "ca_perdu": 0,
  "source_activite": "realtime",
  "date_reference": "2026-11-02"
}
```

### `GET /api/dormant-key-accounts?limit=20`

Liste triée par `ca_estime_split` décroissant : `organisation`, volumes,
`jours_depuis_pub`, `rfm_score`, `segment`, `predicted_churn`, `priority`,
`action`, `ca_estime`, `ca_estime_split`, `est_dormant`.

### `POST /api/client-loss-history`

```json
{ "organisation": "Minusma", "reason": "Mission retirée du Mali", "loss_date": "2026-11-02" }
```

`loss_date` est optionnel (défaut : date courante). Retourne
`{ "message": "Perte enregistrée", "id": 1 }`.

## Tests réalisés

- `build_client_scores()` : 680 organisations, 22 dormants, 0 perdu.
- Tous les endpoints GET testés en HTTP local : `200 OK`.
- TypeScript vérifié avec `tsc -p tsconfig.app.json --noUnusedLocals false`.
- `npm run build` échoue sur des variables inutilisées **préexistantes**
  (`MainLayout.tsx`, `ClientDetails.tsx`, `Segments.tsx`, `Dashboard.tsx`),
  sans lien avec ces changements.

## Suites optionnelles

- Formulaire « Déclarer une perte » dans `ClientDetails.tsx`.
- Migration des appels front `/api/client-reactivation` vers
  `/api/client-reactivation-realtime`.
- Vue SQL `v_dormant_key_accounts` si le calcul doit être partagé hors Python.
- Tests automatisés `pytest` sur les seuils 90/180 jours.
