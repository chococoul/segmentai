# Modèle de churn supervisé — Rapport de validation

> Phase expérimentale, 03/11/2026 — branche `feature/client360-p0`
> Module : `backend/lab/churn/churn_ai.py` — Rapport exécutable : `backend/lab/churn/validate_churn_ia.py`
> Artefact : `backend/lab/churn/churn_model_ia.pkl` (expérimental, non branché dans l'API)

## Pourquoi un nouveau modèle

`churn_model.pkl` (RandomForest sur recency/frequency/monetary) a été entraîné par
`training_data.py` sur un label **dérivé de l'heuristique elle-même**
(`churn_probability >= 60`). Il reproduit la règle : ce n'est pas une prédiction.
Ce rapport documente un modèle entraîné sur des **faits observés**.

## 1. Variables utilisées (11 features)

| Feature | Libellé métier | Type |
|---|---|---|
| `jours_silence` | Jours d'inactivité | entier (jours) |
| `publications_12m` | Volume d'activité sur 12 mois | entier |
| `tendance_activite` | Tendance d'activité (6m vs 6m précédents) | réel 0–3 |
| `part_ao` | Dépendance aux appels d'offres | réel 0–1 |
| `anciennete_jours` | Ancienneté de la relation | entier (jours) |
| `nb_gaps_precedents` | Habitude de silence | entier |
| `gap_median_precedent` | Durée habituelle des silences | réel (jours) |
| `valeur_12m` | Valeur commerciale estimée (12 mois) | entier (FCFA) |
| `jours_depuis_contact` | Dernier contact CRM | entier (9999 = aucun) |
| `touches_90j` | Sollicitations récentes (90 j) | entier |
| `taux_reponse` | Réactivité aux sollicitations | réel 0–1 |

- **Sources** : mêmes tables que la vue SQL `client_activities`
  (`publications_archive`, `tenders_archive`, `publications`, `tenders` actifs).
- **Dédoublonnage** : organisation + titre + jour → **11 806 faits**, 679 organisations,
  périmètre 2014-08-14 → 2026-11-03 (jobs 9 927 / AO 1 879).
- **Sans fuite temporelle** : chaque instantané n'utilise que des faits ≤ sa date ;
  les features CRM sont recalculées par rapport à la date de l'instantané, pas à aujourd'hui.
- Complétude : **100 %** sur les 11 features.

## 2. Qualité des labels

**Cible (landmarking)** — pour un instantané pris à `t` jours de silence :

```
label = 1  si l'organisation sera encore silencieuse 180 jours plus tard
label = 0  sinon (réactivation avant l'horizon)
```

Prospective : à `t = 180`, la question porte sur `t + 180`, pas sur le seuil déjà franchi.
Pas d'instantané : tous les 30 jours de silence.

**Lacunes inter-publications (issues observées)** — 7 433 lacunes > 0 j :

| Tranche | Effectif |
|---|---|
| 1–7 j | 2 803 |
| 8–30 j | 2 562 |
| 31–89 j | 1 163 |
| 90–179 j | 409 |
| 180–364 j | 265 |
| 365–729 j | 131 |
| 730 j+ | 100 |

Fermetures ≥ 180 j : **496** (source principale des positifs issus de lacunes closes).

**Silences en cours (censoring)** — 679 organisations : 387 ont ≥ 2 publications,
**292 n'en ont qu'une seule** ; 489 organisations sont silencieuses depuis ≥ 365 j.

**Jeu d'entraînement** : 9 191 instantanés, 636 organisations, 2014-09-17 → 2026-11-01.

| Label | Effectif | Part |
|---|---|---|
| 0 (réactivation avant 180 j) | 4 150 | 45,2 % |
| 1 (encore silencieux à +180 j) | 5 041 | 54,8 % |

**Traçabilité du label** :

| Provenance | Instantanés | Positifs | Négatifs |
|---|---|---|---|
| Lacune close (issue connue) | 6 077 | 1 927 | 4 150 |
| Silence en cours (issue déjà tranchée) | 3 114 | 3 114 | 0 |

Les issues inconnues sont **écartées, pas devinées** (censoring).

**Labels métier statiques** (descriptifs, non utilisés comme cible) :
dormant RFM ≥ 9 et silence ≥ 90 j : 20 comptes ; forte croissance : 19 ;
en déclin : 27 ; réactivé historiquement (retour après ≥ 90 j de silence) : 210.

## 3. Métriques de validation

### Protocole A — Validation croisée groupée (5 splits, comptes disjoints)

Aucun compte n'apparaît à la fois en entraînement et en test.

| Modèle | AUC | PR-AUC | Acc | Prec | Rec | F1 | Brier |
|---|---|---|---|---|---|---|---|
| **RandomForest (retenu)** | **0,785 ± 0,02** | 0,799 | 0,715 | 0,741 | 0,755 | 0,748 | 0,186 |
| Régression logistique (réf.) | 0,767 | 0,780 | 0,708 | 0,715 | 0,793 | 0,752 | 0,192 |

Le RandomForest apporte une amélioration réelle mais modeste sur la référence
linéaire — à signaler honnêtement (la non-linéarité n'est pas le facteur dominant).

### Protocole B — Split temporel (train < 2024-11-22, test au-delà)

Reproduit le déploiement réel : entraîner sur le passé, prédire le futur.

| | AUC | PR-AUC | Acc | F1 | Brier |
|---|---|---|---|---|---|
| RandomForest | **0,838** | 0,852 | 0,774 | 0,807 | 0,163 |
| Baseline « jours de silence seuls » | 0,680 | 0,703 | — | — | — |
| Baseline prévalence (p = 0,538) | 0,500 | — | — | — | 0,245 |

Le modèle bat nettement la règle monovariée (l'heuristique de recency) et le taux de base.

### Calibration (isotonique sur prédictions out-of-fold, GroupKFold 5)

| | AUC | Brier |
|---|---|---|
| Brut | 0,7843 | 0,1873 |
| **Calibré (isotonique)** | 0,7862 | **0,1845** |

Table après calibration (probabilité annoncée vs taux observé — identiques par construction,
légèrement optimiste, voir limite 9) :

| Intervalle | Prob. prédite | Taux observé | Effectif |
|---|---|---|---|
| 0–20 % | 0,103 | 0,103 | 1 253 |
| 20–40 % | 0,305 | 0,305 | 1 440 |
| 40–60 % | 0,540 | 0,540 | 2 177 |
| 60–80 % | 0,707 | 0,707 | 2 853 |
| 80–100 % | 0,871 | 0,871 | 1 468 |

**Une probabilité annoncée à 90 % correspond à ≈ 90 % d'observations** sur le jeu validé.

### Importance des variables (modèle final)

| Variable | Part |
|---|---|
| Valeur commerciale estimée (12 mois) | 0,245 |
| Volume d'activité sur 12 mois | 0,178 |
| Habitude de silence | 0,169 |
| Ancienneté de la relation | 0,139 |
| Durée habituelle des silences | 0,127 |
| Jours d'inactivité | 0,068 |
| Tendance d'activité | 0,046 |
| Dépendance aux AO | 0,028 |
| Dernier contact CRM / Sollicitations / Réactivité | ≈ 0,000 |

### Explicabilité (valeurs de Shapley par permutation)

Les contributions sont des **valeurs de Shapley** estimées par 32 permutations
depuis le « compte médian » (graine fixe → reproductible) :

```
somme des contributions = P(compte) − P(compte médian)
```

Vectorisé en un seul appel `predict_proba` par prédiction : **0,06 s par compte**.

Exemples (03/11/2026) :

| Compte | Churn | Médian | Top facteurs (Shapley) |
|---|---|---|---|
| Welthungerhilfe | 12 % | 69 % | Valeur 12m −16,3 pts ; Habitude de silence −16,2 pts ; Volume 12m −10,4 pts ; Inactivité 0 j −9,4 pts |
| IMC | 40 % | 69 % | Habitude de silence −12,7 pts ; Valeur 12m −12,7 pts ; Volume 12m −10,8 pts ; Dépendance AO +4,8 pts |
| Minusma | 72 % | 69 % | Habitude de silence −8,7 pts (221 lacunes passées, revenu à chaque fois) ; Dépendance AO +3,3 pts ; Volume 12m +2,7 pts |

## 4. Limites du modèle

1. **Événement observé = publication sur la plateforme.** Un client peut rester actif
   hors plateforme : le label mesure l'activité observée, pas l'activité réelle du compte.
2. **Couverture de collecte inégale dans le temps** : archive jobs arrêtée au 29/09/2026,
   AO au 09/09/2026, table `tenders` active ne conservant que la journée — les silences
   récents des derniers mois peuvent être surestimés.
3. **Population hétérogène** : 292 organisations sur 679 n'ont qu'une seule publication.
   Pour ces comptes, la prédiction est peu discriminante : elle converge vers l'issue
   observée (attrition quasi certaine) — juste, mais peu informatif pour piloter un
   portefeuille actif.
4. **Censoring** : les silences en cours ne sont étiquetés que si l'issue est déjà
   tranchée (silence observé > t + 180 j). Les positifs proviennent majoritairement
   de ces silences longs déjà observés.
5. **CRM quasi vide** (3 actions sur toute la base) : les 3 features CRM ont une
   importance ≈ 0 aujourd'hui. Leur poids réel apparaîtra quand les commerciaux
   saisiront leurs actions.
6. **Horizon unique de 180 jours** : une probabilité à 30/90/365 jours demanderait
   un modèle par horizon.
7. **Jeux presque équilibrés (≈ 45/55)** — le seuil 0.5 n'est pas optimisé métier ;
   la calibration corrige le niveau moyen des probabilités, pas le classement par segment.
8. **Validation interne uniquement** (mêmes sources, mêmes comptes scrapés) —
   ne pas présenter les métriques comme un résultat prospectif hors périmètre.
9. **Calibration isotonique** ajustée sur les mêmes prédictions OOF qu'elle corrige
   (pratique standard, type `CalibratedClassifierCV`) : Brier après calibration
   légèrement optimiste.

## Reproductibilité

```bash
cd backend
.venv\Scripts\python.exe -m lab.churn.validate_churn_ia          # rapport complet + ré-entraînement
.venv\Scripts\python.exe -m lab.churn.smoke_churn <organisation> # prédiction d'un compte
```

## Prochaine étape

Exposer la prédiction sur la fiche client (`GET /api/client-360/{organisation}`),
en la distinguant clairement de l'**indicateur métier** heuristique existant
(`predicted_churn`, qui reste un indicateur de priorisation, jamais présenté
comme une probabilité).
