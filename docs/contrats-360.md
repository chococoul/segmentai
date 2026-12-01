# Contract 360 — module contrats (Phase 1)

> Suivi des contrats de publication (demande du DG). Les montants réels sont
> confidentiels : la valeur est **estimée** depuis le volume publié.

## Source

`Liste des contrats de publications.docx` fournie par la direction : 13
contrats de « sponsoring » + notes de renouvellement.

## Règle d'estimation (validée avec la direction le 26/11/2026)

```
valeur_estimee = jobs(3 ans) × 64 900  +  AO(3 ans) × 112 100
```

- `jobs(3 ans)` / `AO(3 ans)` = publications des 36 derniers mois, lues dans
  `client_activities`.
- `source_valeur = "estimee"` → à afficher avec un badge « Estimé ».

### Clients confidentiels (forfait)

Certains clients (MAS, Morila) publient **anonymement** : leur volume est
masqué derrière des libellés génériques (« Une Société de la place »…), donc
le volume reconstitué vaut 0 à tort. Pour eux :

```
valeur_estimee = forfait × durée du contrat
forfait = moyenne annualisée des contrats à volume visible
```

- `confidentiel = true`, `source_valeur = "estimee_forfait"`.
- Forfait actuel ≈ 2 240 000 FCFA/an (moyenne du portefeuille).

## Le `type` ne vient pas de la source

La liste du DG n'a pas de colonne « type ». Le type se **déduit** par
appartenance à la liste :

| Règle | Type |
|---|---|
| Client dans la liste (sponsoring) | `abonnement` |
| Tout autre client (pas de contrat) | `a_la_publication` |

Les 13 lignes de la liste sont toutes `abonnement`.

## Table `contrats`

| Colonne | Rôle |
|---|---|
| `nom_contrat` | libellé fourni par la direction (unique) |
| `organisation` | nom canonique du compte en base |
| `type` | `abonnement` (défaut) / `a_la_publication` |
| `objet` | `sponsoring` |
| `confidentiel` | vrai si le client publie anonymement |
| `date_debut` / `date_fin` | période du contrat |
| `jobs_3ans` / `tenders_3ans` | volume publié sur 36 mois (0 si confidentiel) |
| `valeur_estimee` | volume × prix unitaire, ou forfait si confidentiel |
| `source_valeur` | `estimee` ou `estimee_forfait` |
| `statut` | `actif` / `renouvele` / `resilie` / `expire` (fait de gestion, issu des notes de la direction) |
| `note` | renouvellement / statut signalé par la direction |

## Rapprochement d'identité (13 clients)

| Contrat | Compte en base |
|---|---|
| Ambassade des Etats Unis | Embassy of the United States of America |
| UMO | UMO Mali |
| NRC | Conseil Norvégien pour les Réfugiés (NRC) |
| Save The Children | Save the Children |
| ONG Acted | ACTED |
| IRC | International Rescue Committee |
| MORILA SA/Timbuktu | Morila SA |
| Société des mines de Komana | Société des Mines de Komana (SMK) SA |
| SEMOS | SEMOS SA |
| IMC | International Medical Corps (IMC) |
| CORICA MINING | CORICA MINING SERVICES |
| Mali Assistance Service | Mali Assistance Services (MAS) |
| SAER Emploi | SAER EMPLOI |

## Résultat (import du 26/11/2026)

Valeur totale estimée (3 ans) ≈ **74 M FCFA**. Top 5 :

| Contrat | Valeur estimée |
|---|---|
| UMO | 19 204 500 |
| Save The Children | 10 808 800 |
| NRC | 9 469 500 |
| IRC | 9 392 800 |
| SAER Emploi | 5 970 800 |

## Points de vigilance

1. **Deux contrats à volume nul** sur 3 ans : *Mali Assistance Services* (fin
   2027, encore actif) et *Morila SA*. Soit ils sous-consomment un forfait
   payé, soit leurs publications sont absentes de l'archive.
2. **Statut de renouvellement — résolu.** Le statut est désormais un fait de
   gestion (`actif` / `renouvele` / `resilie` / `expire`) issu des notes de la
   direction, plus une simple déduction de `date_fin`. UMO, SAVE, SEMOS, NRC,
   ACTED → `renouvele` ; IMC → `resilie`. Ces statuts sont **exclus** de la
   liste `echeances_a_relancer` (rien à faire dessus).

## API

- `GET /api/contrats` — liste des contrats, valeurs estimées, statuts,
  `taux_consommation`, `sous_consommation`.
- `GET /api/contrats/echeances?seuil=90` — contrats à notifier (échéance proche
  ou dépassée, hors `renouvele`/`resilie`).
- `GET /api/contrats/sans-contrat` — clients actifs sans contrat (prospects).
- `python -c "from app.services.contrats import importer_contrats; importer_contrats()"` — réimport.

## Usage vs volume (taux de consommation)

Pour détecter les contrats **sous-consommés** (le client paie un forfait mais
publie moins qu'avant, donc risque de non-renouvellement) :

```
taux_consommation = volume(12 derniers mois) ÷ volume annuel moyen (3 ans ÷ 3)
```

- `sous_consommation = true` si `taux_consommation < 50 %` (risque de départ).
- `sur_consommation = true` si `taux_consommation > 120 %` (opportunité d'upsell).
- Indéfini pour les clients confidentiels (volume masqué).

Au 26/11/2026 : *SEMOS SA* (181 %) est sur-consommé ; *Société des Mines de
Komana* (18 %) et *CORICA MINING* (0 %) sont sous-consommés.

## Sans contrat (prospects)

`clients_sans_contrat()` renvoie les organisations actives (publication dans les
12 derniers mois) qui n'apparaissent pas dans `contrats` et portent un nom réel
(les libellés confidentiels ne sont pas qualifiables). Triées par volume.
175 prospects au 26/11/2026, dont Mine Fekola (585), Lithium du Mali SA (385),
CICR (275).
