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
| 3 (partiel) | CORS restreint à une liste blanche | **Fait** — l'authentification des POST reste à faire |
| 2 (partiel) | Secrets sortis du code vers `backend/.env` (git-ignoré) | **Fait** — **la clé n8n et le mot de passe Postgres restent à révoquer** |

Autres nettoyages faits au passage :

- `Segments.tsx` supprimé : page morte (non routée) affichant 3 publications inventées, doublon de `Publications.tsx`. La route `/segments` redirige désormais vers `/publications`.
- Colonne « Statut » de la page Clients supprimée : elle déduisait une activité à partir du **nombre** de publications, ce qui n'est pas une mesure de récence.
- Navigation complète (7 entrées) avec état actif via `NavLink` ; logo corrigé vers `/assets/images/logo1.png` ; route 404 → accueil.
- `.pyc` retirés de l'index Git ; `__pycache__/` et `*.pyc` ajoutés au `.gitignore`.

### Constat à traiter avant toute démo

La base `malibaara_insights` contient **22 publications et 18 organisations**, dont **0 Premium** (maximum 3 publications par organisation). Avec le seuil Premium ≥ 5, le segment haut est vide : les camemberts et les KPI « Premium » affichent des zéros. Soit le jeu de données est un échantillon de développement, soit le seuil doit être calibré sur la distribution réelle. À trancher avant la prochaine présentation.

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

### 3. Pas d'authentification, CORS ouvert

`backend/app/main.py:10-16` : `allow_origins=["*"]` **avec** `allow_credentials=True` — combinaison invalide en plus d'être ouverte. Aucune route n'est protégée, y compris les écritures :

- `POST /api/client-notes` — n'importe qui écrit dans la base
- `POST /api/client-loss-history` — n'importe qui déclare un client perdu
- `POST /api/sync` — n'importe qui déclenche un scraping complet

**Correctif :** liste blanche d'origines, clé API ou session, et protéger les POST.

### 4. URL d'API codée en dur 22 fois sur `127.0.0.1:8000`

Réparties dans `Dashboard.tsx` (15), `Analytics.tsx` (2), `Automations.tsx` (2), `Customers.tsx`, `Publications.tsx`, `ReactivationClients.tsx`.
**Conséquence :** l'application ne fonctionne que sur la machine de développement.
**Correctif :** un seul client `src/lib/api.ts` lisant `import.meta.env.VITE_API_URL`.

---

## P1 — Cohérence des données (le plus grave pour la crédibilité)

### 5. Définitions concurrentes du mot « segment »

| Emplacement | Règle |
|---|---|
| `analytics.py` (`/api/dashboard`, `/api/organisations`) | Premium ≥ **5** publications, Active 2–5, Occasionnelle < 2 — **désormais** dérivée de `app/services/segmentation.py` |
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
- ~15 scripts `probe_*.py` / `explore_*.py` à la racine du backend → `scripts/`.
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
