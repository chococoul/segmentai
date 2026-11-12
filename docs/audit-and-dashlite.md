# SegmentAI — audit technique & produit

**Date :** 12 novembre 2026
**Périmètre :** `backend/` (FastAPI), `frontend/` (React 19 + Vite 8 + Tailwind 4), `docs/`
**Méthode :** lecture du code, exécution de `tsc -b`, inspection de l'historique Git, comparaison avec DashLite 3.4.0.

---

## Verdict en une phrase

Le moteur analytique est solide et le problème métier est bien choisi, mais **le produit n'est ni déployable ni cohérent** : le build échoue, deux secrets sont dans le dépôt, et le même client est classé « Premium » sur une page et « Occasionnelle » sur une autre.

Priorité : **P0 (48 h) → P1 (1 semaine) → P2/P3 ensuite.** Ne pas toucher au design avant P0/P1.

---

## État d'avancement — 12 novembre 2026

Traité dans cette passe (vérifié : `tsc -b` propre, `eslint .` propre, `npm run build` vert, backend importable et endpoints testés sur la base réelle).

| # | Correctif | Statut |
|---|---|---|
| 1 | Build vert — suppression du code mort (20 erreurs TS) | **Fait** |
| 4 | `src/lib/api.ts` + `VITE_API_URL`, 22 URLs en dur supprimées | **Fait** |
| 5 | Segmentation unique — `app/services/segmentation.py` | **Partiel** — une seule définition par volume (dashboard + liste clients). Le scoring RFM de `client_score.py` reste une **seconde famille** de segments (VIP…), utilisée par `/api/recommendations` ; les deux doivent être réconciliées (voir P1 §5) |
| 6 | KPI « VIP » distinct de « Futurs VIP » | **Fait** |
| 7 | Carte « CA TTC » branchée sur `business_metrics.ca_ttc` | **Fait** |
| 8 | « Bonjour Sayon » → « Tableau de bord » | **Fait** |
| 9 | « publications affichées » → « organisations affichées » | **Fait** |
| 10 | Bouton « Voir » → lien vers la fiche client | **Fait** |
| 3 | CORS restreint à une liste blanche | **Fait** |
| 3 bis | Protection des écritures — `app/security.py`, en-tête `X-API-Key` sur tout POST/PUT/PATCH/DELETE, échec fermé (503) si la clé serveur est absente | **Fait** — vérifié : 401 sans clé, 422 puis 200 avec clé. Voir la limite ci-dessous |
| 2 | Secrets sortis du code vers `backend/.env` (git-ignoré) | **Fait** |
| 2 bis | Rotation du mot de passe PostgreSQL | **Fait** — rôle dédié `segmentai_app`, `postgres` change de mot de passe, `pg_hba.conf` laissé en `scram-sha-256` |
| 2 ter | Nettoyage de l'historique Git (`git filter-repo`) et force-push de `main` et `master` | **Fait** — 0 occurrence des deux secrets dans tous les objets Git |
| 2 quater | **Clé API n8n** | **Fait** — clé `SegmentAI Automations` tournée dans n8n (Settings → n8n API → Rotate), nouvelle valeur dans `backend/.env`. Vérifié : nouvelle clé 200, ancienne 401 |

### Limite de la protection des écritures

`VITE_WRITE_API_KEY` est compilé dans le bundle JavaScript : toute personne qui charge l'application peut le lire dans les outils de développement. C'est un contrôle de **joignabilité** (un scan externe ou un autre poste ne peuvent plus écrire), pas une authentification. Pour un déploiement multi-utilisateurs il faut des comptes, une page de connexion et des sessions — le travail est chiffré (≈ 1 jour) et n'a pas été fait ici.

### Rotation de la clé n8n — procédure

> **Fait le 12/11/2026.** n8n 2.42 propose une action **Rotate** sur la clé (Settings → n8n API → menu *Actions*) qui la révoque et en émet une nouvelle sous le même nom et les mêmes scopes. Nouvelle valeur dans `backend/.env` ; l'ancienne clé répond 401. La procédure ci-dessous reste valable pour une future rotation.

1. Ouvrir n8n (`http://localhost:5678`), se connecter en administrateur.
2. **Settings → n8n API** (ou *API Keys*), supprimer la clé existante, en créer une nouvelle.
3. Copier la valeur dans `backend/.env` : `N8N_API_KEY=...`
4. Redémarrer l'API. `/api/automation-workflows` renvoie 503 tant que la clé est vide, et l'erreur n8n remonte au lieu d'un écran vide.
5. Vérifier que l'ancienne clé est refusée : `curl -H "X-N8N-API-KEY: <ancienne>" http://localhost:5678/api/v1/workflows`

L'ancienne clé a circulé dans l'historique Git d'un dépôt **privé** (GitHub répond 404 en anonyme). Elle n'est donc pas publique, mais elle est compromise au sens strict : la rotation reste nécessaire.

Autres nettoyages faits au passage :

- `Segments.tsx` supprimé : page morte (non routée) affichant 3 publications inventées, doublon de `Publications.tsx`. La route `/segments` redirige désormais vers `/publications`.
- Colonne « Statut » de la page Clients supprimée : elle déduisait une activité à partir du **nombre** de publications, ce qui n'est pas une mesure de récence.
- Navigation complète (7 entrées) avec état actif via `NavLink` ; logo corrigé vers `/assets/images/logo1.png` ; route 404 → accueil.
- Page **Publications** : elle ne lisait que `publications` (22 offres d'emploi) et ignorait `tenders` (41 appels d'offres). Le fil est désormais unifié (`app/services/publications.py`), avec échéance et statut **ouvert / clôturé** calculé sur la `deadline` — 40 des 41 appels sont déjà clos, les afficher sans le dire serait le même défaut que « 606 clients à risque ». Tri sur une date parsée : « 3 Novembre » ne doit pas se classer après « 12 Novembre ».
- Liste des **clients** (`/api/organisations`, `/api/secteurs`, `/api/villes`) : elle ne comptait que `publications`. Les **19 organisations qui ne publient que des appels d'offres** (FHI360, Helvetas Mali, Plan International, Sasakawa…) étaient absentes de la liste des clients. Les trois endpoints lisent maintenant le même fil que la page Publications, avec le détail `offres_emploi` / `appels_offre` / `appels_ouverts`. Effet de bord assumé : le segment commercial porte sur le total, donc 2 Premium et 9 Active au lieu de 0 et 2.
- `/api/dashboard` et `/api/business-metrics` : ils lisaient `publications` seul. Le taux d'appels d'offres valait donc **0 %** et les 41 appels étaient facturés **0 FCFA** (3 895 000 FCFA HT manquants). Les deux endpoints passent par `type_counts()`.
- **Intitulés d'appels d'offres** : `tenders.title` était vide sur 41 lignes — le dump `tenders_details.json` ne contenait pas le titre. L'API publique du site (`malibaara-services.com/Tenders/list` et `/archive/list`) porte `tenderNumber` + `title` : `app/services/tender_titles.py` rapproche les deux et a rempli **40 des 41** intitulés. Le 41e (Helvetas, n° 4004) est absent des deux listes et reste vide plutôt que deviné. `run_sync()` appelle ce rattrapage après chaque synchronisation, sinon le bouton « Synchroniser les offres » reperdrait les titres.
- **Identité des organisations** : « SOMISY » et « Societe des Mines de Syama (SOMISY-SA) » sont la même société (confirmation client du 12/11/2026). Le rapprochement vit dans `app/services/organisation_identity.py` : normalisation casse/espaces, plus une table d'alias confirmés. `normalize_organisations.py` a aligné **94 graphies** dans toutes les tables source — essentiellement des espaces parasites (`'ADRA Mali '`), plus l'alias SOMISY. Le portefeuille passe de **690 à 679 organisations** (les doublons étaient des lignes distinctes) et SOMISY affiche enfin son historique complet : **169 offres + 2 appels d'offres**, au lieu de 113 et 56 séparés.
- `.pyc` retirés de l'index Git ; `__pycache__/` et `*.pyc` ajoutés au `.gitignore`.

### Constat à traiter avant toute démo

Le fil complet (offres + appels) contient **63 publications et 35 organisations** — après fusion des graphies SOMISY et ADRA Mali. 22 offres d'emploi, 41 appels d'offres, dont 18 organisations ne publient **que** des appels. La segmentation porte sur le total : **2 Premium** (Projet d'Appui aux Structures de Gouvernance, 8 appels ; FHI360, 7 appels), **11 Active**, **22 Occasionnelle**. Les deux Premium viennent donc exclusivement des appels d'offres : la lecture « 0 Premium » qui figurait ici était l'artefact d'une table lue seule. Le seuil reste à calibrer sur l'historique (`publications_archive` : 15 258 lignes ; `tenders_archive` : 2 881).

---

## P0 — Bloquants (à corriger immédiatement)

### 1. Le build échoue — aucun artefact déployable

`npm run build` lance `tsc -b` et s'arrête sur **20 erreurs** TS6133/TS6196 (imports et variables jamais utilisés) :

```
src/layouts/MainLayout.tsx(3,3): 'Users' is declared but its value is never read.
src/pages/Dashboard.tsx(15,10): 'LineChart' … (16,10): 'Line' … (19,10): 'CartesianGrid' …
src/pages/Dashboard.tsx(100,7): 'segmentData' … (107,7): 'churnData' …
src/pages/Segments.tsx(30,11): 'search' …
```

Conséquence : pas de `dist/`, donc pas de mise en production possible.
**Correctif :** supprimer le code mort (il y en a beaucoup, voir P1) plutôt que désactiver `noUnusedLocals`.

### 2. Deux secrets sont dans Git — à révoquer, pas seulement à déplacer

| Secret | Fichier | Statut |
|---|---|---|
| Mot de passe PostgreSQL (mot de passe trivial, aujourd'hui révoqué) | `backend/app/database.py:7` | **commité dans HEAD** |
| Clé API n8n (JWT complet) | `backend/app/api/analytics.py:554-558` | **commitée dans HEAD** |

Les deux sont dans l'historique : les supprimer du fichier ne suffit pas.
**Actions, dans cet ordre :** régénérer la clé n8n → changer le mot de passe Postgres → passer par `.env` + `pydantic-settings` → ajouter un `config.py` → nettoyer l'historique (`git filter-repo`) avant tout push public.

> **Fait le 12/11/2026.** Postgres : rôle `segmentai_app` créé, mot de passe de `postgres` changé, historique réécrit et poussé (`main`, `master`). n8n : seule la clé reste à régénérer depuis son interface (voir la procédure en haut de ce document).

### 3. Pas d'authentification, CORS ouvert

`backend/app/main.py:10-16` : `allow_origins=["*"]` **avec** `allow_credentials=True` — combinaison invalide en plus d'être ouverte. Aucune route n'est protégée, y compris les écritures :

- `POST /api/client-notes` — n'importe qui écrit dans la base
- `POST /api/client-loss-history` — n'importe qui déclare un client perdu
- `POST /api/sync` — n'importe qui déclenche un scraping complet

**Correctif :** liste blanche d'origines, clé API ou session, et protéger les POST.

> **Fait le 12/11/2026.** `app/security.py` exige `X-API-Key` sur toute méthode d'écriture sous `/api`, et refuse tout s'il n'y a pas de clé serveur. Toutefois, la clé étant livrée dans le bundle, il reste nécessaire de construire une vraie authentification utilisateur avant un déploiement multi-clients.

### 4. URL d'API codée en dur 22 fois sur `127.0.0.1:8000`

Réparties dans `Dashboard.tsx` (15), `Analytics.tsx` (2), `Automations.tsx` (2), `Customers.tsx`, `Publications.tsx`, `ReactivationClients.tsx`.
**Conséquence :** l'application ne fonctionne que sur la machine de développement.
**Correctif :** un seul client `src/lib/api.ts` lisant `import.meta.env.VITE_API_URL`.

---

## P1 — Cohérence des données (le plus grave pour la crédibilité)

### 5. Définitions concurrentes du mot « segment »

| Emplacement | Règle |
|---|---|
| `analytics.py` (`/api/dashboard`, `/api/organisations`) | Premium ≥ **5** publications, Active 2–5, Occasionnelle < 2 — dérivée de `app/services/segmentation.py`. Depuis le 12/11/2026, « publications » = **offres d'emploi + appels d'offres** (fil unifié), et non plus la seule table `publications` |
| `client_score.py` (`segment_client`) | VIP / … basé sur le score RFM |

~~`Customers.tsx:31-35`~~ (Premium ≥ 50 / ≥ 20) : supprimé, la page lit maintenant le champ `segment` renvoyé par l'API.

Reste à faire : les deux familles coexistent toujours — le **volume** de publications (liste clients, KPI du dashboard) et le **score RFM** (VIP, recommandations). Un compte à 6 publications est « Premium » par volume et peut être « à risque » par RFM. Ce n'est pas faux, mais il faut le dire explicitement dans l'interface (deux colonnes nommées différemment, par exemple « Volume » et « Valeur RFM »), ou fusionner les deux dans `client_score.py`.

### 6. KPI dupliqué : « VIP » et « Futurs VIP » affichent la même valeur

`Dashboard.tsx:414-430` — les deux cartes utilisent `futureVipCount`.
**Correctif :** « VIP » = comptes déjà VIP (`riskSummary` / `churn-summary`), « Futurs VIP » = la requête actuelle.

### 7. Carte « CA TTC » vide

`Dashboard.tsx:435` — rend littéralement `FCFA │ │`. La donnée existe (`/api/business-metrics` → `ca_ttc`) mais n'est jamais consommée (état `metrics` déclaré, jamais lu).
**Correctif :** brancher `formatCompactFcfa(metrics.ca_ttc)`.

### 8. « Bonjour Sayon 👋 » en dur

`Dashboard.tsx:396` — un prénom en dur dans un produit destiné à des clients.
**Correctif :** nom de l'utilisateur connecté, ou salutation neutre.

### 9. Libellé faux sur la page Clients

`Customers.tsx:67` — affiche « {n} publications affichées » alors que `n` est un nombre d'**organisations**.
**Correctif :** « {n} organisations ».

### 10. Bouton « Voir » mort

`Customers.tsx:120-124` — aucun `onClick`. L'utilisateur clique, rien ne se passe.
**Correctif :** `Link` vers `/clients/:organisation`.

### 11. « AI Insights » = f-strings

`analytics.py:84-107` et `535-544` : les « insights » sont des phrases à trous. C'est légitime et moins coûteux qu'un LLM, **mais** la communication produit dit « AI-Powered Insights ». Le score de churn, lui, vient bien d'un modèle (`churn_model_ia.pkl`, 10 Mo, validé dans `docs/churn-model-validation.md`) — c'est un vrai atout, à mettre en avant à la place.

---

## P2 — Architecture & performance

### 12. Tableau de bord = 15 requêtes × rechargement complet des tables

`Dashboard.tsx:156-206` déclenche 15 appels en parallèle. Côté backend, chaque endpoint appelle `load_db_data()` / `load_tenders()` (`pandas.read_sql` sur toute la table) puis agrège en Python :

- `/api/dashboard`, `/api/insights`, `/api/secteurs`, `/api/villes`, `/api/trends`, `/api/business-metrics` → 6 chargements complets identiques
- `/api/client-segments`, `/api/client-risk`, `/api/recommendations`, `/api/client-reactivation`, `/api/risk-summary` → `build_client_scores()` recalculé à chaque appel

**Correctif :** un endpoint agrégé `GET /api/dashboard/summary` (une requête SQL, cache 60 s) + index sur `date_publication_date`, `nom_entreprise`, `organisation`.

### 13. React Query est installé mais jamais utilisé

0 occurrence de `useQuery` / `QueryClient` dans `src/`. Donc : pas de cache, pas de retry, pas d'état `isLoading`, pas d'invalidation après synchronisation.
**Correctif :** `QueryClientProvider` + un hook par ressource (`useDashboard()`, `useClient360()`). C'est le gain le plus rapide du projet.

### 14. Aucun état de chargement, d'erreur ou de vide

Tous les `catch` font `console.error` et rien d'autre. Sur une panne réseau, l'écran affiche des zéros — pire que vide, car faux.

### 15. `analytics.py` : 1 344 lignes, ~60 endpoints dans un seul routeur

Classes Pydantic redéfinies deux fois (`ReactivationAction` lignes 27 et 212 ; `BaseModel` importé lignes 25 et 753), imports au milieu du fichier.
**Correctif :** découper en `routers/clients.py`, `tenders.py`, `risk.py`, `automations.py`, `sync.py`.

### 16. Divers

- `POST /api/sync` bloque puis `window.location.reload()` côté UI.
- `LIMIT 300` codé en dur dans `/api/client-reactivation`.
- `/api/trends` renvoie une ligne **par date de publication** (non borné).
- Prix unitaires codés en dur dans `business_metrics()` (55 000 / 95 000 FCFA) → table de paramètres.
- ~15 scripts `probe_*.py` / `explore_*.py` à la racine du backend : les 8 sondes `probe_*.py` sont archivées dans `backend/lab/` (lecture seule, non importées) ; le lot `churn_ai.py` / `explore_labels.py` reste à trancher.
- `.pyc` suivis par Git (visibles dans `git status`).
- Aucun test automatisé (`pytest` absent) ; `docs/implementation-plan.md` le reconnaît : « Tests et validation → manuelle ».

---

## P3 — Interface

1. **4 routes sur 8 sont inaccessibles** : la navigation de `MainLayout.tsx` ne contient que Tableau de bord, Réactivation, Automatisations, Paramètres. Clients, Publications, Analytics et la fiche client n'existent dans aucun menu. `/segments` pointe vers `Publications` — le mismatch de nom est une dette.
2. Aucun état actif dans la navigation (`NavLink` au lieu de `Link`).
3. Pas de sidebar mobile / repliable.
4. `MainLayout` importé dans les 8 pages au lieu d'une route `layout`.
5. Logo : `src="../../assets/images/logo1.png"` (chemin relatif fragile) alors que le fichier est dans `public/assets/images/`.
6. Emojis en titres de section (🤖 📈 🩺 💰 🚨 ⭐) — signal « prototype » sur un produit d'analyse vendu.
7. Pas de 404, pas d'error boundary.
8. Accessibilité : boutons icône sans `aria-label`, pas de focus visible, `text-slate-500` sur blanc (contraste ~4,6:1, limite), tableaux sans `scope`.
9. Tokens incohérents : `rounded-xl` / `rounded-2xl` / `rounded-3xl`, `text-slate-500` / `text-slate-700` mélangés.
10. Deux camemberts pour des données hiérarchiques ; libellés qui se chevauchent à petite taille.

---

## Recommandation produit

Le cœur de valeur est **« quel grand compte décroche, pour combien de FCFA, et à qui parler cette semaine »**. C'est excellent. Le tableau de bord l'enterre sous 14 blocs dont plusieurs se répètent.

**Cible : une file d'action en page d'accueil.**
`Client · CA à risque · jours d'inactivité · raison · action recommandée · bouton "marquer comme contacté"`.

Et surtout : **la boucle de résultat manque**. Les tables `client_reactivation_history` et `client_loss_history` existent et l'API sait écrire dedans, mais aucune page ne les utilise. Or c'est l'argument de vente décisif : « 12 comptes relancés ce mois, 3 réactivés, 41 M FCFA récupérés ». Sans cette mesure, SegmentAI reste un tableau de bord, pas un outil de rétention.

---

# DashLite pour SegmentAI ?

## Ce que contient réellement le template (mesuré)

`C:\Users\Awa\Downloads\dashlite\dashlite-v3.4.0\dashlite-template`

| Élément | Réalité |
|---|---|
| Framework CSS | **Bootstrap 5** + classes propriétaires `nk-*` |
| `dashlite.css` | **1 031 942 octets** (≈ 1 Mo) ; version minifiée 859 Ko |
| `bundle.js` | **986 841 octets** (≈ 987 Ko) |
| Graphiques | fichiers JS DOM (`charts/chart-*.js`, `example-chart.js`), **pas React** |
| Icônes | police Nioicon + FontAwesome + Bootstrap Icons |
| Build | aucun — HTML statique, `<base href="../">` |
| Versions | HTML uniquement (Laravel annoncé séparément) — **pas de version React** |
| Plus | RTL, 5 skins, mode sombre |

## Réponse courte

**Oui, on peut adapter DashLite — mais pas en le déposant dans le projet.**

SegmentAI est en React 19 + Tailwind 4. DashLite est du HTML + Bootstrap 5 + JS DOM. Ce sont deux systèmes de style incompatibles : les fusionner signifie réécrire chaque page.

## Trois options

### A. Remplacement complet — à éviter
Charger `dashlite.css`, réécrire tous les `className` en classes Bootstrap/`nk-*`.
- **Coût :** 1,5 à 2 semaines (8 pages, dont `ClientDetails.tsx` = 32 Ko à lui seul)
- **Coût caché :** Recharts abandonné au profit d'ApexCharts ou des scripts DOM ; +1 Mo de CSS et ~1 Mo de JS ; deux systèmes d'icônes à réconcilier (Nioicon vs `lucide-react`) ; perte de la vélocité Tailwind sur les évolutions futures
- **Bénéfice réel :** nul, sinon l'apparence — obtenable autrement.

### B. Transplantation de la coque — recommandé
Garder React + Tailwind. Reproduire en Tailwind **uniquement les éléments de structure** de DashLite :
sidebar à sections + mode compact, header avec recherche et menu utilisateur, anatomie de carte, en-tête de page, barre d'outils de tableau, états vides, palette et rayons extraits de `dashlite.css`.
- **Coût :** 1 à 2 jours
- **Résultat :** le rendu DashLite sans la dette Bootstrap
- **Bonus :** on corrige au passage les P3 (nav incomplète, état actif, mobile, tokens).

### C. Kit admin natif React + Tailwind
TailAdmin, Notus React, Tremor. Moins de travail que DashLite, React natif.
- **Coût :** 2 à 3 jours, mais dépendance supplémentaire et migration d'un kit inconnu.

## Ce qu'il faut prendre de DashLite — et ce qu'il faut laisser

**Prendre :** la coque sidebar/header, la carte (titre + actions + corps), la barre d'outils de tableau, le motif stat-card, les tokens sombre/clair, la densité du menu.

**Laisser :** les scripts de graphiques (Recharts fait déjà le travail en React), la police d'icônes Nioicon (garder `lucide-react`), et surtout **la densité extrême** — DashLite est pensé pour afficher 30 widgets ; SegmentAI a besoin de moins de blocs et plus lisibles.

**Licence :** DashLite est un article ThemeForest (~24 $), licence généralement liée à **un seul projet final**. Ce dépôt ressemble à un livrable client (« Segmentation clients ») : vérifier les conditions avant de le livrer.

## Santé du portefeuille et organisations parties ailleurs

### Ce que le composant `PortfolioHealth` peut et ne peut pas devenir

Le composant fourni (Bootstrap, classes `cs-*`, `progress`, `bg-success`) repose sur quatre notions : **clients**, **services**, **états valide / bientôt expiré / expiré**, **prochaine échéance**. SegmentAI n'en a que deux.

| Notion du composant | Équivalent SegmentAI |
|---|---|
| `clients[]` | une organisation |
| `services[]` | une publication (offre d'emploi ou appel d'offres) |
| `valid` / `soon` / `expired` | **aucun équivalent** : pas de contrat, pas de date d'expiration |
| `nextService` | la prochaine relance (`client_reactivation_realtime`) |
| `sectionsCount`, `scope actif/archivé` | **aucun équivalent** : pas d'archivage |

La transposition retenue garde l'anatomie (un chiffre clé, une jauge empilée, une carte « prochaine action ») et remplace les trois états par la **récence d'activité**, seule mesure réellement disponible :

- **Actifs** — dernière activité ≤ 90 jours : 64 organisations
- **À relancer** — 91 à 365 jours : 125 organisations
- **Dormants** — plus de 365 jours : 499 organisations (72 % du portefeuille)

Le composant est dans `frontend/src/components/portfolio/PortfolioHealth.tsx` (Tailwind, aucun `cs-*`, aucun Bootstrap) et lit `GET /api/portfolio-health`. Il est monté dans la section « Santé du Portefeuille Clients » du tableau de bord.

Ce qui a été **volontairement jeté** : `progress` / `progress-bar`, `bg-success` / `bg-warning` / `bg-danger`, `dot dot-sm`, et le couple `statusOf` / `StatusChip` (SegmentAI n'a ni date d'expiration ni statut de service à dériver).

### Le vrai sujet : silence sur Malibaara ≠ client perdu

Une organisation qui n'a rien publié depuis 18 mois peut être dans trois situations très différentes :

1. **Elle a fermé** ou gelé ses recrutements.
2. **Elle publie ailleurs** — Malipage, Emploi Mali, LinkedIn, sa page Facebook, son site.
3. **Elle publie rarement** — 1 appel d'offres par an, rythme saisonnier.

Les compter ensemble comme « churn » fabrique un chiffre faux, et un chiffre faux dans un tableau de bord coûte plus cher qu'un chiffre absent. Aujourd'hui SegmentAI ne peut observer que sa propre source : il mesure donc *l'absence*, pas la *perte*.

**À faire, dans cet ordre :**

**1. Séparer l'état (durable) de l'événement (daté).**

`client_loss_history` existe déjà (vide) et reste le journal : un départ déclaré, une date, un motif. Ajoutez une table d'état, une ligne par organisation :

```sql
CREATE TABLE organisation_status (
    organisation         text PRIMARY KEY,
    etat                 text NOT NULL DEFAULT 'inconnu'
                         CHECK (etat IN ('actif', 'dormant',
                                         'parti_concurrent', 'ferme',
                                         'inconnu')),
    concurrent           text,      -- 'Malipage', 'Emploi Mali', 'LinkedIn'...
    confiance            smallint NOT NULL DEFAULT 0
                         CHECK (confiance BETWEEN 0 AND 100),
    preuve_url           text,      -- l'annonce vue ailleurs
    derniere_verification date,
    notes                text
);
```

Et dans `client_loss_history`, remplacez le `reason` libre par un code (`fermeture`, `budget`, `parti_concurrent`, `inconnu`) plus une colonne `concurrent`. Un motif en texte libre n'est pas agrégeable.

**2. Détecter au lieu de supposer.** n8n est déjà installé : un workflow hebdomadaire prend les organisations à plus de 365 jours d'inactivité, cherche le nom sur Malipage / Emploi Mali / LinkedIn, et écrit `etat`, `concurrent`, `preuve_url`, `confiance`. Ce qui n'est pas trouvé reste `inconnu` — et `inconnu` doit déclencher un appel, pas une conclusion.

**3. Afficher le taux de confirmation.** Le KPI honnête n'est pas « 499 clients perdus » mais :

> 499 comptes silencieux · 128 confirmés partis (dont 74 vers Malipage) · 41 fermés · 330 à qualifier

Sans le dernier nombre, le premier est une opinion.

### Écran « Preuves de veille » — implémenté le 12/11/2026

Plutôt qu'une table d'état (`organisation_status`) **plus** un journal, une seule table : `organisation_verification`, **une ligne = une vérification, une date, une source**. L'état courant d'une organisation est simplement sa dernière ligne (`DISTINCT ON`). Il n'y a donc pas deux sources de vérité à réconcilier.

```sql
CREATE TABLE organisation_verification (
    id           serial PRIMARY KEY,
    organisation text NOT NULL,
    checked_on   date NOT NULL DEFAULT CURRENT_DATE,
    source       text NOT NULL,   -- malipage | emploi_mali | linkedin |
                                  -- facebook | site_web | appel | email
    result       text NOT NULL,   -- parti_concurrent | publie_ailleurs_site |
                                  -- actif_ailleurs | ferme | inconnu
                                  -- (+ annonce_trouvee, écrit par le robot)
    evidence_url text,
    confidence   smallint NOT NULL DEFAULT 0 CHECK (confidence BETWEEN 0 AND 100),
    notes        text,
    origin       text NOT NULL DEFAULT 'humain',  -- humain | robot
    review       text NOT NULL DEFAULT 'confirme', -- propose | confirme | rejete
    published_on date,            -- date de l'annonce (celle du site)
    matched_name text,            -- nom tel qu'écrit sur le site
    created_at   timestamptz NOT NULL DEFAULT now()
);
```

- `backend/app/services/verification.py` : `ensure_table()` (idempotent, appelé par le `lifespan` de `main.py`), `create_record`, `create_proposal`, `review_record`, `list_records`, `daily_summary`, `totals`, `current_status`, `portfolio_organisations`.
- Endpoints : `GET /api/verification-meta`, `GET /api/verification-summary`, `GET /api/verification-records`, `POST /api/verification-records`, `POST /api/verification-records/{id}/review`, `POST /api/verification-ingest` (tous derrière le middleware `X-API-Key`).
- Écran `/veille` : KPI (preuves, organisations, jours, partis, à qualifier, **à valider**), file de validation, fil groupé **par jour**, formulaire de saisie avec lien de preuve et confiance pré-remplie selon le résultat.
- `backend/verify_destinations.py` produit la liste de travail triée par CA exposé, avec les requêtes de recherche déjà encodées (`backend/exports/`, git-ignoré).

Règle produit tenue dans l'interface : **`inconnu` est une tâche, pas un départ.** Il alimente le KPI « à qualifier » et n'entre jamais dans « partis ». Deux passes espacées de 30 jours avant de conclure quoi que ce soit.

### Détection automatique sur Malipages — implémentée le 12/11/2026

Le principe : **on ne surveille pas 690 clients, on surveille la source.** Un site d'annonces publie 10 à 30 offres par jour ; le rapprochement avec le portefeuille se fait ensuite en mémoire, en quelques millisecondes.

Faits vérifiés en direct (à conserver : ils fondent la conception) :

| Vérification | Résultat |
|---|---|
| `malipage.com` | Domaine **expiré**, redirige vers `malipages.com` |
| `robots.txt` | Autorise `User-agent: *` ; interdit `/cv/` et `/wp-admin/` ; bloque les bots SEO |
| Sitemaps | `company-sitemap.xml` = 329 entreprises ; les annonces n'y figurent **pas** |
| Page entreprise | Liste les annonces actives (liens `/emplois/<slug>/`) |
| Page annonce | JSON-LD `JobPosting` : `hiringOrganization.name`, `datePosted`, `validThrough` |
| `emploi.ml` | Domaine inexistant |
| `emploimali.com` | **Cloudflare managed challenge** : `403` + `cf-mitigated: challenge` sur toutes les URL. `robots.txt` servi, et il autorise `search=yes, ai-train=no, use=reference` |
| LinkedIn / Facebook | CGU interdisent l'extraction |

Chaîne d'ingestion (`backend/app/services/malipages.py`) :

1. lire `company-sitemap.xml`, rapprocher les slugs des noms du portefeuille ;
2. visiter la page entreprise, récupérer les URL d'annonces ;
3. lire le JSON-LD de chaque annonce **inconnue** ;
4. ne retenir que les annonces dont `hiringOrganization.name` correspond au portefeuille — le JSON-LD fait foi, pas la page où le lien a été trouvé (les barres latérales croisent les annonces) ;
5. écrire une **proposition** `origin='robot'`, `review='propose'`, jamais un résultat humain.

Confiance robot, décroissante avec l'âge de `datePosted` : < 30 j → 70, 30–90 j → 55, 90–365 j → 35, > 1 an → 15, moins 10 si le nom a dû être rapproché approximativement (« CNFA » ↔ « CNFA MALI »).

Garde-fous :

- contrainte unique `(source, evidence_url)` : une annonce déjà vue ne crée pas de doublon ;
- `skip_urls` : une URL connue n'est pas re-téléchargée ;
- une proposition ne compte dans **aucun** KPI de perte avant validation ; la confirmer la classe `parti_concurrent`, la rejeter la sort de l'écran (la ligne reste en base) ;
- délai entre requêtes (`delay`), agent identifiable, aucune authentification contournée, aucune donnée personnelle (les CV sont hors périmètre et interdits par `robots.txt`).

Coût : une exécution quotidienne sur 40 entreprises ≈ 120 requêtes HTTP, sans clé payante. Le premier passage complet (80 entreprises, 200 annonces) a produit 5 propositions pour 99 annonces listées — les annonces des organisations déjà actives ne sont pas des nouvelles.

Deux façons de lancer :

```bash
# ponctuel / diagnostic / premier passage
python ingest_malipages.py --dry-run --limit-companies 60
python ingest_malipages.py --limit-companies 80 --delay 0.3

# récurrent : n8n importe backend/n8n/veille-malipages.json
# et définit SEGMENTAI_WRITE_KEY dans son environnement
```

Le workflow n8n appelle `POST /api/verification-ingest` avec `{"limit_companies": 40, "max_jobs": 120, "delay": 1}`. La clé d'écriture n'est **pas** dans le JSON du workflow : il lit `$env.SEGMENTAI_WRITE_KEY`.

> La clé API n8n de service n'a pas le droit de créer des workflows (`403 Forbidden` sur `POST /api/v1/workflows`) : l'import se fait depuis l'interface n8n (*Import from File*), pas par script. C'est aussi la bonne pratique — un jeton de service ne doit pas modifier la configuration.

**Limites assumées :** les annonces ne sont pas dans les sitemaps, on dépend donc des pages entreprises ; certaines annonces expirées renvoient 404 (ignorées, pas devinées) ; LinkedIn et Facebook sont hors périmètre. Pour les organisations sans page Malipages, il faut une API de recherche — phase 2, non faite.

**Emploi Mali (`emploimali.com`) n'est pas ingéré, volontairement.** Le site répond `403` avec `cf-mitigated: challenge` sur chaque URL : un challenge JavaScript anti-robot est activé. Son `robots.txt` autorise pourtant la recherche (`search=yes, use=reference`) — mais une autorisation de `robots.txt` ne justifie pas de contourner une protection technique. Trois voies honorables, dans l'ordre de coût :

1. **manuel** — la source `emploi_mali` existe dans l'écran ; on ouvre le site, on vérifie, on colle l'URL. `verify_destinations.py` génère la requête `site:emploimali.com` prête à cliquer ;
2. **index d'un moteur** (phase 2) — c'est l'index qui a lu le site, pas nous, et cela reste dans le périmètre `search=yes` du site ;
3. **accord / flux** — demander un RSS ou un accès partenaire ; c'est la seule voie durable si la source devient commercialement importante.

Un navigateur sans interface (Playwright) franchirait le challenge, mais ce serait précisément la course que ce module cherchait à éviter : un scraper à maintenir, une protection à contourner, et un jour une IP bloquée.


**4. Découper l'action commerciale en deux axes** — récence chez vous, présence ailleurs :

| | Actif ailleurs | Introuvable ailleurs |
|---|---|---|
| **Silencieux chez vous** | Win-back : « nous diffusons aussi sur X » — il n'est pas perdu, il est multi-canal | Appel de qualification, puis nurturing annuel |
| **Actif chez vous** | Compte sain à équiper (multi-diffusion, alertes) | Compte sain |

### La conséquence stratégique

Si vos clients publient sur Malipage et Emploi Mali, alors **ces sites sont des sources de données, pas des motifs de perte**. Deux réponses possibles :

- **Se battre sur le volume d'annonces** : vous perdez, Malipage a plus de trafic et plus d'annonceurs.
- **Devenir la vue unifiée** : ingérer aussi Malipage et Emploi Mali, et vendre ce que les job boards ne savent pas faire — « qui recrute, dans quel secteur, qui a arrêté, qui relancer ». C'est exactement ce que SegmentAI prétend déjà être ; il lui manque la deuxième source.

Tant que SegmentAI n'a qu'une source, sa « santé du portefeuille » mesure la santé de Malibaara, pas celle du marché. C'est un choix défendable, mais il faut l'écrire dans l'interface.

## Verdict

**Option B.** Le problème de SegmentAI n'est pas sa charte graphique — c'est qu'il ne compile pas, qu'il expose ses secrets et qu'il contredit ses propres chiffres. Refaire l'habillage avant de corriger cela revient à repeindre une maison dont les fondations bougent.

---

## Plan proposé

**Semaine 1 — P0 + P1 (le produit devient présentable)**
1. Nettoyer le code mort → `npm run build` vert
2. Révoquer la clé n8n, changer le mot de passe Postgres, passer en `.env`
3. `src/lib/api.ts` + `VITE_API_URL` ; CORS restreint ; protéger les POST
4. Une seule segmentation, côté backend ; supprimer les recalculs du front
5. Corriger les 5 bugs visibles (KPI dupliqué, CA TTC, libellé, bouton, prénom en dur)

**Semaine 2 — P2**
6. `GET /api/dashboard/summary` + index SQL
7. React Query + états de chargement/erreur
8. Découper `analytics.py`

**Semaine 3 — P3 + coque DashLite (option B)**
9. Navigation complète avec état actif, sidebar mobile, layout route
10. Coque Tailwind inspirée de DashLite, tokens, accessibilité
11. Page d'accueil = file d'action ; brancher `client_reactivation_history`

---

## Règle de fermeture et tableau de bord (novembre 2026)

**Règle métier retenue.** Une société qui n'a rien publié sur Malibaara depuis un an — et pour laquelle le robot n'a trouvé aucune publication ailleurs — est marquée **fermée**. C'est une règle de gestion, pas une preuve juridique : elle est donc affichée avec son motif, jamais présentée comme un fait.

Deux statuts distincts, pour ne pas confondre déduction et preuve :

| Champ | Sens | Source |
|---|---|---|
| `est_ferme_confirme` | fermeture documentée | `client_loss_history` ou `organisation_verification` (`result='ferme'`, `review='confirme'`) |
| `est_ferme_auto` | silence ≥ 365 jours **et** aucune preuve d'activité ailleurs dans les 365 derniers jours | `client_score.SILENCE_FERMETURE_JOURS` |
| `est_perdu` | historique de perte uniquement | `client_loss_history` |

Une annonce récente retrouvée ailleurs (`parti_concurrent`, `publie_ailleurs_site`, `actif_ailleurs`, `annonce_trouvee`, hors preuve rejetée) **annule** la fermeture automatique : le compte n'est ni actif ici, ni fermé, il est « actif ailleurs » (3 comptes au 12/11/2026).

MINUSMA est la première fermeture confirmée par un humain (`record_closures.py`, 12/11/2026, confiance 100). Elle sort des relances et des recommandations ; sa valeur historique reste visible dans `structural-losses`.

**Conséquences sur les chiffres.** Le portefeuille compte 679 organisations, dont 60 actives, 125 à relancer (91–365 jours), 491 fermées et 3 actives ailleurs. Les comptes fermés sortent des dénominateurs de risque : le CA à risque tombe à 5,4 % et les « clients à risque » passent de 607 à 131. La segmentation et le risque de churn ne portent plus que sur les 188 comptes ouverts — sinon 491 comptes fermés écrasent les graphiques.

**Une seule source par chiffre.** `/api/portfolio-health`, `/api/executive-insight` et `/api/risk-summary` lisent tous `build_client_scores` ; `/api/client-reactivation-realtime` applique la même borne (91–365 jours, fermetures exclues) pour que le KPI et la liste affichent le même nombre de comptes. Le flux courant (`/api/dashboard`) reste distinct : 63 publications portées par 35 organisations, à ne pas confondre avec les 679 organisations du portefeuille historique.

**Interface.** Le tableau de bord a été réorganisé en quatre blocs : portefeuille (chiffre de tête + statuts), flux courant, résumé exécutif calculé, puis risque et santé. La barre latérale devient un tiroir sous 1024 px avec fermeture par Échap. Les libellés « Jobs »/« AO » sont remplacés par « Offres d'emploi »/« Appels d'offres », et les pourcentages sont écrits avec la virgule décimale française.
