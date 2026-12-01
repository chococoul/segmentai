# Revue produit — Fiche client `/clients/:organisation`

**Rôles combinés :** Product Manager, expert CRM, Business Analyst, UX Designer.
**Périmètre :** `frontend/src/pages/clients/ClientDetails.tsx` + endpoints
`/api/client-reactivation/{org}`, `/api/client-history/{org}`,
`/api/client-recent-activity/{org}`, `/api/client-reactivation-history/{org}`,
`/api/client-notes/{org}`.
**Date :** 02/11/2026.
**Verdict :** la page est une **fiche d'activité**, pas encore une **fiche CRM
actionnable**. Elle affiche correctement l'historique de publication, mais elle
cache les données CRM déjà disponibles, n'explique pas ses scores et contredit le
moteur de priorisation.

---

## 1. Preuves observées

| Constat | Preuve |
| --- | --- |
| La priorité affichée contredit le moteur | Minusma : fiche = « Normale / Campagne email » ; moteur = « Critique / Appel immédiat ». IMC : fiche = « Haute / Relance commerciale » ; moteur = « Critique / Appel immédiat ». |
| Le « Score » n'est pas un score | `ClientDetails.tsx` affiche `jobs + tenders + interactions`, en rouge quelle que soit la valeur. Un gros client sain paraît donc plus alarmant qu'un petit client perdu. |
| Le bouton « Ajouter une note » ne fait rien | `motion.button` sans `onClick` ; la fonction `addNote` existe mais n'est jamais branchée. |
| Deux fonctions mortes | `addNote` et `addAction` sont déclarées mais jamais appelées. |
| Des endpoints CRM existent mais ne sont pas utilisés | `/api/client-campaigns/{org}` et `/api/client-loss-history/{org}` ne sont jamais appelés par la page. |
| L'usage CRM réel est quasi nul | 2 actions, 1 note, 0 campagne, 0 perte sur ~700 organisations. |
| L'insight est un template | `generate_insight()` concatène les mêmes phrases pour tous les comptes ; il ne cite ni RFM, ni valeur, ni prochaine action. |
| La recherche d'identité est ambiguë | `/api/client-reactivation/{org}` fait `ILIKE '%org%'` puis `df.iloc[0]` : en cas de variantes (`Fekola` / `Fekola SA`, `ADRA Mali` / `ADRA MALI`), la fiche peut afficher le mauvais enregistrement. |
| Aucun état d'erreur | Les appels `axios` n'ont pas de `catch` ; en cas d'échec la page reste sur « Chargement... ». |
| Auteur figé | `addNote` envoie `auteur: "Sayon"` en dur. |

---

## 2. Analyse par axe

### 2.1 Informations business manquantes

| Information | Pourquoi c'est critique | Disponibilité |
| --- | --- | --- |
| Score RFM (3–15) + composantes R/F/M | Comprendre *pourquoi* le compte est prioritaire | Calculé dans `client_score.py`, non exposé sur la fiche |
| Segment (VIP / Actif / À risque / À reconquérir) | Aligner la conversation commerciale | Calculé, non affiché |
| Churn heuristique + niveau d'alerte | Prioriser sans confondre avec une probabilité | Calculé, non affiché |
| CA estimé (split jobs/AO) | Dimensionner l'enjeu financier | Calculé dans `ca_estime_split`, non affiché |
| Part des appels d'offres | Un client AO ne se relance pas comme un client emploi | Calculable |
| Ancienneté et cycle de vie | Distinguer un compte historique d'un compte récent | `premiere_activite` affichée sans durée |
| Secteur / ville | Personnaliser l'approche | Présent dans `publications` (snapshot partiel) |
| Dernier titre publié | Ouvrir la conversation sur un fait concret | Disponible via les activités récentes |
| Source et fraîcheur de la donnée | Éviter d'agir sur des archives périmées | Non affiché |
| Rang dans le portefeuille | Situer le compte | Calculable |
| Statut commercial (actif / en veille / perdu) | Savoir si l'on relance ou si l'on clôt | Table `client_loss_history` non exploitée |

### 2.2 Fonctionnalités CRM manquantes

- **Propriétaire du compte** : aucun champ `owner` ; impossible de savoir qui pilote la relation.
- **Prochaine action planifiée** : pas de date de relance, pas de rappel, pas de tâche.
- **Timeline unifiée** : publications, notes, actions et campagnes sont dans quatre blocs séparés, sans chronologie commune.
- **Campagnes** : historique disponible en base, jamais affiché (envoi, ouverture, clic).
- **Pertes** : `client_loss_history` existe, aucun moyen de déclarer ou visualiser une perte depuis la fiche.
- **Contacts** : pas de nom, rôle, e-mail, téléphone, consentement.
- **Statut et cycle de vie** : pas de statut CRM, pas de raison de mise en veille.
- **Doublons / variantes** : aucune fusion ni alerte sur les noms proches.
- **Journal d'audit** : aucune trace de qui a modifié quoi.
- **Notes** : ajout cassé, pas d'édition, pas de suppression, pas de pièce jointe.
- **Recherche et filtres dans l'historique** : tables paginées mais non filtrables par canal, résultat ou période.

### 2.3 Insights IA manquants

| Insight attendu | État actuel | Proposition |
| --- | --- | --- |
| Explication du score | Aucune | Reason codes : « +5 fréquence (244 interactions) », « +1 récence (143 j) », « +4 valeur (17,4 M FCFA) ». |
| Prochaine meilleure action | Phrase générique | Recommandation datée, canal, angle d'approche, impact attendu. |
| Facteurs de risque | Absents | Silence après un pic, baisse YoY, dépendance aux AO, compte mono-canal. |
| Détection d'anomalie | Aucune | « Activité divisée par 3 sur 12 mois », « premier silence > 90 j depuis 2019 ». |
| Résumé de la relation | Aucun | « Dernier échange : appel du 12/09, pas de réponse ; 2 tentatives en 90 j. » |
| Score de confiance | Aucun | Afficher la qualité de la donnée et la confiance de la reco. |
| Clients similaires | Aucun | « 3 comptes comparables ont répondu à une relance téléphonique. » |
| Message suggéré | Aucun | Brouillon e-mail/LinkedIn contextualisé par secteur et dernier titre. |
| Alerte data quality | Aucune | « 2 variantes de nom détectées », « archive arrêtée au 29/09 ». |

### 2.4 Actions manquantes

| Action | État | Priorité |
| --- | --- | --- |
| Ajouter une note | Bouton cassé | P0 |
| Enregistrer un contact (canal, résultat, commentaire) | Modale fonctionnelle mais déconnectée du contexte | P0 |
| Planifier une relance (date + propriétaire) | Absent | P1 |
| Assigner le compte | Absent | P1 |
| Envoyer un e-mail / lancer une campagne | Absent | P1 |
| Déclarer une perte | API existe (ajoutée), UI absente | P1 |
| Réactiver un compte perdu | Absent | P2 |
| Fusionner des variantes de nom | Absent | P2 |
| Exporter la fiche (PDF/CSV) | Absent | P2 |
| Mettre en veille / snooze | Absent | P2 |
| Éditer les coordonnées | Absent | P2 |

### 2.5 KPIs manquants

| KPI | Définition | Valeur pour l'agent |
| --- | --- | --- |
| RFM | Somme R+F+M (3–15) | Comprendre la priorité |
| Churn heuristique | 5/25/70/90 | Savoir si le compte décroche |
| CA estimé | jobs × 64 900 + AO × 112 100 | Dimensionner l'effort |
| Jours depuis le dernier **contact** | `CURRENT_DATE − max(action_date)` | Éviter de sur-solliciter |
| Touches sur 90 j | Nombre d'actions récentes | Mesurer la pression commerciale |
| Taux de réponse | Réponses positives / actions | Évaluer la qualité du canal |
| Prochaine action due | Date + propriétaire | Savoir quoi faire aujourd'hui |
| Tendance 12 mois | Interactions vs 12 mois précédents | Voir le décrochage |
| Part AO | AO / interactions | Adapter le discours |
| Rang portefeuille | Rang par CA estimé | Prioriser |
| Ancienneté | `derniere − premiere` | Comprendre la relation |

### 2.6 Visualisations manquantes

1. **Timeline mensuelle** (et non seulement annuelle) jobs vs AO, avec marqueur des actions CRM.
2. **Décomposition RFM** en trois barres ou radars, avec les seuils.
3. **Jauge de récence** positionnée sur 30 / 90 / 180 jours.
4. **Funnel de relance** : actions → réponses → réactivations.
5. **Heatmap mois × type** pour repérer les cycles de publication.
6. **Comparaison au segment** : CA, interactions, récence vs médiane des pairs.
7. **Sparklines** dans les cartes KPI (12 derniers mois).
8. **Badge de fraîcheur** de la donnée (archive vs temps réel).

---

## 3. Améliorations priorisées

### Critique (P0 — à faire avant toute nouvelle fonctionnalité)

| # | Amélioration | Problème résolu | Effort |
| --- | --- | --- | --- |
| C1 | **Source unique de priorité** : la fiche utilise le même moteur que la liste et le dashboard | Contradiction Minusma / IMC | S |
| C2 | **Remplacer « Score » par RFM + segment + churn + reason codes** | Score opaque et trompeur | S |
| C3 | **Réparer le bouton « Ajouter une note »** + états vide/erreur | Fonction annoncée mais inopérante | XS |
| C4 | **Afficher campagnes, pertes et dernière action** | Données CRM invisibles | S |
| C5 | **Résolution d'identité** : match exact + variantes fusionnées | Risque d'afficher le mauvais client | M |
| C6 | **États loading / 404 / erreur partielle** | Page bloquée sur « Chargement... » | S |

### Haute valeur (P1 — prochain cycle)

| # | Amélioration | Impact | Effort |
| --- | --- | --- | --- |
| H1 | Prochaine action planifiée (date, propriétaire, canal) | Transforme la fiche en outil de travail | M |
| H2 | Timeline unifiée publications + notes + actions + campagnes | Contexte en un coup d'œil | M |
| H3 | KPI de contact : jours depuis dernier contact, touches 90 j, taux de réponse | Évite la sur-sollicitation | S |
| H4 | KPI de valeur : CA estimé split, part AO, rang, tendance 12 mois | Priorisation commerciale | S |
| H5 | Bouton « Déclarer une perte » branché sur l'API | Sort les comptes morts du pipeline | S |
| H6 | Graphiques : timeline mensuelle, décomposition RFM, jauge de récence | Compréhension immédiate | M |
| H7 | Résumé IA factuel : constat, cause, recommandation, confiance | Décision plus rapide | M |

### Nice-to-have (P2 — exploration)

| # | Amélioration | Effort |
| --- | --- | --- |
| N1 | Message suggéré par canal (e-mail, téléphone, LinkedIn) | M |
| N2 | Clients similaires et benchmark de segment | M |
| N3 | Export PDF/CSV de la fiche | S |
| N4 | Fusion de doublons depuis l'UI | M |
| N5 | Répertoire de contacts + consentement | M |
| N6 | Heatmap et analyse de cohortes | M |
| N7 | Snooze, rappels, alertes | M |
| N8 | Journal d'audit des modifications | S |

---

## 4. Plan d'implémentation

### Principe directeur

Créer **un seul endpoint agrégé** `GET /api/client-360/{organisation}` qui devient
la source de vérité de la fiche, plutôt que de multiplier les appels et les
définitions. Les anciens endpoints restent disponibles pour compatibilité.

### Contrat cible (extrait)

```json
{
  "identite": {
    "organisation": "International Medical Corps (IMC)",
    "variantes": ["International Medical Corps (IMC)"],
    "premiere_activite": "2016-02-02",
    "derniere_activite": "2026-06-12",
    "jours_inactivite": 143,
    "source": "realtime",
    "fraicheur": "2026-11-02"
  },
  "scoring": {
    "rfm_score": 12,
    "recency_score": 2,
    "frequency_score": 5,
    "monetary_score": 5,
    "segment": "Actif",
    "predicted_churn": 25,
    "priority": "Critique",
    "est_dormant": true,
    "raisons": [
      "Fréquence élevée : 244 interactions",
      "Valeur élevée : 17 440 400 FCFA estimés",
      "Silence de 143 jours"
    ]
  },
  "valeur": {
    "ca_estime": 17440400,
    "part_ao": 15.6,
    "rang_portefeuille": 1
  },
  "relation": {
    "derniere_action": "2026-09-12",
    "jours_depuis_contact": 51,
    "touches_90j": 2,
    "prochaine_action": null,
    "proprietaire": null,
    "statut": "actif"
  },
  "activite": { "annuelle": [], "mensuelle": [], "recente": [] },
  "crm": { "notes": [], "actions": [], "campagnes": [], "pertes": [] },
  "insight": {
    "constat": "...",
    "cause": "...",
    "recommandation": "...",
    "confiance": "Élevée"
  }
}
```

### Phase 0 — Contrat et cohérence (0,5 j)

| Volet | Contenu |
| --- | --- |
| Base | Aucune migration. |
| Service | `get_client_360(organisation)` dans `client_score.py` : réutilise `build_client_scores()`, agrège notes/actions/campagnes/pertes. |
| API | `GET /api/client-360/{organisation}` ; match exact d'abord, puis variantes normalisées. |
| React | `ClientDetails.tsx` consomme un seul appel ; suppression des 5 appels séparés. |
| Critère d'acceptation | La priorité affichée est identique à celle du dashboard et de la liste pour 100 % des comptes testés. |

### Phase 1 — Corrections critiques (1,5 j)

| Volet | Contenu |
| --- | --- |
| Base | Index sur `client_reactivation_history(organisation)` ; index sur `client_notes(organisation)`. |
| API | Champs `rfm_score`, `segment`, `predicted_churn`, `est_dormant`, `ca_estime`, `jours_depuis_contact` dans la réponse 360. |
| React | Carte « Santé du compte » (RFM + composantes + raison codes) ; cartes CRM (dernière action, campagne, perte) ; bouton note réparé ; états loading/erreur/404. |
| Critère d'acceptation | Ajout de note visible sans rechargement ; aucune fiche sans explication du score ; erreur API affichée. |

### Phase 2 — Boucle d'action (2,5 j)

| Volet | Contenu |
| --- | --- |
| Base | `ALTER TABLE client_reactivation_history ADD COLUMN owner text, ADD COLUMN due_date date, ADD COLUMN outcome_at timestamptz;` |
| API | `PATCH /api/client-reactivation-history/{id}` (résultat, due_date) ; `POST /api/client-loss-history` déjà disponible ; `GET /api/client-tasks?owner=`. |
| Service | Calcul des KPI de contact (jours depuis contact, touches 90 j, taux de réponse) ; prochaine action due. |
| React | Bloc « Prochaine action » (date, propriétaire, canal) ; timeline unifiée ; bouton « Déclarer une perte » avec confirmation ; KPI contact. |
| Critère d'acceptation | Une action planifiée apparaît dans la file de l'agent ; une perte déclarée retire le compte des relances. |

### Phase 3 — Insights et visualisations (2,5 j)

| Volet | Contenu |
| --- | --- |
| Base | Aucune. |
| API | `insight` enrichi : constat, cause, recommandation, confiance ; comparaison au segment. |
| React | Timeline mensuelle, décomposition RFM, jauge de récence, funnel de relance, sparklines ; export PDF/CSV. |
| Critère d'acceptation | Chaque insight cite au moins un chiffre et une action ; chaque graphique a un titre, une période et une source. |

### Phase 4 — Consolidation (1 j)

| Volet | Contenu |
| --- | --- |
| Base | Table `organisation_aliases(alias_key, canonical_name, confidence, source)`. |
| API | `GET /api/organisation-aliases`, fusion assistée. |
| React | Bandeau « variantes détectées » + action de fusion ; répertoire de contacts ; snooze. |

**Total estimé : ~8 jours-homme** pour une équipe de 1 à 2 développeurs, hors
authentification et audit (prérequis séparés).

---

## 5. Mesure du succès

| Métrique | Baseline | Cible 8 semaines |
| --- | --- | --- |
| Fiches avec score expliqué | 0 % | 100 % |
| Actions enregistrées / semaine | 2 (total historique) | 20 |
| Notes ajoutées / semaine | 1 (total historique) | 10 |
| Comptes critiques couverts par une action | Inconnu | ≥ 60 % |
| Temps pour ouvrir et qualifier une fiche | Non mesuré | < 30 s |
| Taux d'erreur API visible | Silencieux | 0 % silencieux |

## 6. Risques et dépendances

- **Identité client** : sans table d'alias, la fusion reste fragile ; ne pas
  automatiser avant validation manuelle.
- **Pas d'authentification** : `owner` et l'audit n'ont de sens qu'avec des
  utilisateurs identifiés. À traiter avant déploiement externe.
- **Migration** : ajouter des colonnes à `client_reactivation_history` est
  réversible, mais nécessite une sauvegarde.
- **Cohérence des vues** : `client_reactivation` et
  `client_reactivation_priority` restent deux modèles ; la fiche doit basculer
  sur le moteur unique avant d'afficher de nouveaux KPI.
- **Données partielles** : secteur/ville ne sont disponibles que dans le
  snapshot courant ; afficher « non renseigné » plutôt qu'inventer.
