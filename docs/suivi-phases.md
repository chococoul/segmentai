# Fiche de contrôle — SegmentAI

**Projet :** SegmentAI — plateforme d'analyse de la relation client
**Étude de cas :** Malibaara / D3K Inc.
**Auteur :** Sayon COULIBALY
**Échéance :** soutenance mi-mars 2027
**Dernière mise à jour :** 1er décembre 2026

> Cochez les cases au fur et à mesure (`[ ]` → `[x]`) et notez les dates dans le
> journal en bas. Une phase est « terminée » quand toutes ses cases sont cochées.

---

## Vue d'ensemble

| Phase | Contenu | Heures | Statut | Démarrée | Terminée |
|---|---|---|---|---|---|
| **0 — Reprendre la main** | scoring unifié, seuils, backfill | 30 h | ✅ **Terminé** | 18/11/2026 | 18/11/2026 |
| **1 — Contract 360** | échéances de contrats (demande DG) | 55 h | ✅ **Terminé** | 26/11/2026 | 26/11/2026 |
| **2 — Socle de données** | bronze/silver/gold, 18 285 fiches | 70 h | ✅ **Terminé** | 27/11/2026 | 27/11/2026 |
| **3 — Universalisation** | tenant, moteur YAML, démos | 20 h | ✅ **Terminé** | 27/11/2026 | 01/12/2026 |
| **Laboratoire Spark** | Amdahl, skew, T(1)/T(P) | 30 h | ⬜ À faire | — | — |
| **Intelligence artificielle** | identité, renouvellement | 15 h | ⬜ À faire | — | — |
| **Soutenance** | rapport, slides, démo | 25 h | ⬜ À faire | — | — |

**Légende :** `[x]` fait · `[ ]` à faire · ✅ Terminé · ⏳ En cours/attente · ⬜ À faire

---

## Phase 0 — Reprendre la main · ✅ Terminé (18/11/2026)

- [x] **A — Un seul moteur de priorité** : le Python devient la référence, les 3 vues SQL neutralisées
- [x] **B — Un seul vocabulaire de segments** : « Fréquent/Régulier/Occasionnel » (volume) ≠ RFM (valeur)
- [x] **C — Nettoyage des `print()`** de production (→ `logging`)
- [x] **D — `strict`, `lang="fr"`, code mort supprimé**
- [x] **Seuils adaptatifs** : `rythme_client`, `silence_norme`, rehaussement de priorité
- [x] **2 endpoints cassés réparés** : `churn-predictions` (KeyError) et `automation-workflows` (502)
- [x] **États d'erreur frontend** : Dashboard, Analytics, Automations, Réactivation
- [x] **Backfill réécrit + versionné** : `backfill_malibaara.py` + `check_backfill.py`
- [x] **Chiffres du dossier corrigés** : 1 272 lignes, 680 orgs, 18 285 fiches uniques

---

## Phase 1 — Contract 360 · ✅ Terminé (26/11/2026)

- [x] Schéma `contrat` (2 types : abonnement / à la publication)
- [x] Import de la liste des organisations sous contrat (CSV/Excel)
- [x] Résolution d'identité — fusion « US Embassy » ×2
- [x] Écran des échéances J-90 / J-60 / J-30
- [x] Valeur à risque à 90 jours (badge « Estimé » + sensibilité)
- [x] Usage vs volume contractuel (seuil d'alerte 50 %)
- [x] Valeur d'exemple paramétrée + traçabilité de l'origine
- [x] Tests + recette avec la direction

---

## Phase 2 — Socle de données · ✅ Terminé (27/11/2026)

- [x] Zone bronze : `raw_*` en ajout seul + `ingestion_run` (points de reprise)
- [x] Zone silver : typage, dédoublonnage, référentiel `organisation`
- [x] Chargement de l'archive (18 285 fiches uniques, dates limites, descriptions)
- [x] Qualité : dbt, tests de non-nullité / unicité / fraîcheur
- [x] Zone gold : martes précalculés (une seule définition par indicateur)
- [x] Sauvegarde + restauration testée

---

## Phase 3 — Universalisation · ✅ Terminé (01/12/2026)

- [x] Colonne `tenant_id` + filtrage systématique
- [x] Moteur de scoring configurable (variables, seuils, segments en YAML)
- [x] Deux jeux de données synthétiques : e-commerce + cabinet

---

## Laboratoire Big Data · ✅ Terminé (01/12/2026)

- [x] Expérience 1 — **Amdahl** : lecture séquentielle vs parallèle des 18 285 fiches — f = 0,206, plafond 4,9×, plateau dès 4 cœurs
- [x] Expérience 2 — **Skew** : la clé nulle (32,4 %, 2 962× la médiane) et non l'ambassade — salting mesuré, résultat négatif assumé
- [x] Expérience 3 — **T(1)/T(P)** : DuckDB 42 ms, PostgreSQL 265 ms, Spark 1 585 ms à P=1 — rapport `docs/laboratoire-bigdata.md`

---

## Intelligence artificielle · ⬜ À faire

- [ ] M2 — Résolution d'identité (non supervisé, fusion des doublons)
- [ ] M3 — Renouvellement de contrat (heuristique → survie)

---

## Soutenance · ⬜ À faire

- [ ] Rapport écrit
- [ ] Slides de présentation
- [ ] Démo en direct + répétition

---

## Journal

| Date | Événement |
|---|---|
| 18/11/2026 | **Phase 0 terminée** (9/9 tâches) : scoring unifié, seuils adaptatifs, backfill versionné, états d'erreur, chiffres corrigés |
| 26/11/2026 | **Phase 1 terminée** : module contrats, 13 contrats importés, écran des échéances, valeurs estimées et taux de consommation |
| 27/11/2026 | **Phase 2 terminée** : migrations, bronze/silver/gold (dbt, 36 tests au vert), sauvegarde et restauration testées |
| 27/11/2026 | **Phase 3 démarrée** : `tenant_id`, moteur de scoring YAML, 3 verticales configurées ; jeux de démonstration à générer |
| 01/12/2026 | **Phase 3 terminée** : jeux synthétiques e-commerce (13 clients) et cabinet (14 clients), génération déterministe, scoring des deux verticales |
