# Phase 0 — Correction des données (fiche client Embassy)

> Objectif du plan : *« Un même client affiche la même priorité sur la fiche,
> la liste et le tableau de bord. »*
>
> Cette étape a montré que le problème n'était pas l'affichage : **la base
> elle-même était fausse**. On corrige d'abord la donnée, ensuite les écrans.

## 1. Le symptôme

La fiche « Embassy of the United States of America » affichait :

- 237 jours de silence ;
- churn 90/100, priorité « Critique », badge « Grand compte dormant » ;
- statut « actif » (contradictoire) ;
- 230 interactions (226 jobs + 4 AO).

Or le site Malibaara montrait des publications les **11 juin, 17 juillet,
21 août et 2 octobre 2026**.

## 2. Les quatre causes racines

| # | Cause | Preuve |
|---|-------|--------|
| 1 | Les publications « actives » avaient **toutes une date NULL** | `publications` : 42/42 `date_publication_date IS NULL` |
| 2 | L'archive n'avait pas été rescrapée depuis le **7 octobre** | `max(scraped_at) = 2026-10-07`, offre 16449 (2 oct.) absente |
| 3 | Le client était **éclaté en deux identités** | « US Embassy » (18 actes) ≠ « Embassy of the United States of America » (225 actes) |
| 4 | Le scraper d'archive faisait un **TRUNCATE** | perte totale si l'API échoue, aucune mise à jour des offres existantes |

Conséquence : la récence ne voyait ni les 18 actes de « US Embassy », ni la
publication du 19 novembre (« Bodyguard »). D'où les 237 jours.

## 3. Les corrections

| Fichier | Correction |
|---------|------------|
| `backend/app/services/dates_fr.py` | **Nouveau.** Un seul parseur « 2 Octobre 2026 » → `date`. Gère les accents (`Août`/`Aout`). |
| `backend/app/services/sync_service.py` | Le sync actif remplit désormais `date_publication_date` à l'import. |
| `backend/scrape_jobs_archive.py` | **Réécrit** : plus de `TRUNCATE`, upsert par `reference_id`, parsing des dates, nom canonique dès l'import. |
| `backend/app/services/organisation_identity.py` | Alias confirmé `us embassy` → `Embassy of the United States of America`. |
| `backend/backfill_publication_dates.py` | **Nouveau.** Répare les 42 dates déjà en base (mode simulation par défaut). |
| `backend/normalize_organisations.py` | Utilisé pour aligner les 318 graphies (espaces parasites, alias). |

### Côté affichage (même si la cause était la donnée)

| Fichier | Correction |
|---------|------------|
| `backend/client_score.py` | `statut` dérivé : Fermé > Perdu > Dormant > À relancer > Actif. Segment RFM « Actif » renommé **« Fidèle »** (plus de collision avec le statut). |
| `frontend/.../ClientDetails.tsx` | Badges étiquetés « Priorité · … » / « Segment RFM · … » ; carte « Santé » clarifiée (segment historique vs risque de récence). |

## 4. Vérification

```powershell
# Depuis backend/
.\.venv\Scripts\python.exe backfill_publication_dates.py            # simulation
.\.venv\Scripts\python.exe backfill_publication_dates.py --apply
.\.venv\Scripts\python.exe normalize_organisations.py               # simulation
.\.venv\Scripts\python.exe normalize_organisations.py --apply
.\.venv\Scripts\python.exe scrape_jobs_archive.py                   # upsert
```

Résultat sur la fiche Embassy :

```
statut      : Actif
segment     : VIP
priorité    : Faible
churn       : 5 / 100
inactivité  : 7 jours
dernière    : 2026-11-19
interactions: 249 (245 jobs + 4 AO)
```

Le chiffre 249 est cohérent : 244 offres US archivées + 1 offre active
« Bodyguard » (19 nov.) + 4 appels d'offres. L'API « embassy » renvoie 248
entrées car elle inclut les 4 offres de *The British Embassy*.

## 5. Leçons à retenir

1. **La récence se calcule sur une date, jamais sur du texte.** Une colonne
   `date` NULL rend une publication invisible pour le scoring, même si elle
   compte dans les volumes.
2. **Un client = un nom.** Tant que deux graphies coexistent, chaque écran peut
   voir une moitié de l'histoire.
3. **Pas de `TRUNCATE` dans un import.** Un upsert par identifiant naturel
   (`reference_id`) est plus sûr et met à jour les corrections.
4. **Avant de corriger un écran, vérifier la donnée.** Ici, l'écran disait la
   vérité de la base… qui était fausse.

## 6. Audit global — le problème existait-il ailleurs ?

**Oui.** L'audit `backend/audit_data_quality.py` a trouvé trois familles de
défauts sur l'ensemble du portefeuille.

### 6.1 Accents non normalisés (systémique)

`normalize_key` conservait les accents : « Santé Monde » et « SANTE MONDE »
étaient deux clients. Corrigé (décomposition Unicode, accents retirés).

### 6.2 Alias manquants (16 groupes fusionnés)

| Graphies fusionnées | Cible retenue |
|---|---|
| Humanite et Inclusion / Humanité et Inclusion | Humanité et Inclusion |
| Medecins du monde Belgique / Médecins du Monde Belgique | Médecins du Monde Belgique |
| SANTE MONDE / Santé Monde | Santé Monde |
| SOS Villages d'Enfants / … Mali | SOS Villages d'Enfants Mali |
| Agra / Agra Mali | Agra Mali |
| Muso / ONG MUSO / Organisation MUSO | Muso |
| ITM / CABINET ITM SARL / LE CABINET ITM SARL | CABINET ITM SARL |
| MAG / Mines Advisory Group (MAG) | Mines Advisory Group (MAG) |
| GBLOBAL RH PLUS / GLOBAL RH PLUS | GLOBAL RH PLUS |
| Accord / Acord | Acord |
| FAO / FAO Mali | FAO |
| Coris Bank / Coris Bank International Mali | Coris Bank International Mali |
| Helvetas / Helvetas Mali | Helvetas Mali |
| Ultim Mines Operations / … Mali | Ultim Mines Operations Mali |
| Capital / Capital Drilling | Capital Drilling |
| Talents / TALENTS PLUS CONSEILS MALI | TALENTS PLUS CONSEILS MALI |
| US Embassy / Embassy of the United States… | Embassy of the United States of America |

Résultat : ~300 lignes d'archive + ~90 lignes d'appels d'offres réécrites.

### 6.3 Homonymes à ne PAS fusionner

L'audit propose aussi des paires qui se ressemblent mais sont des **entités
distinctes** : PACT / Social Impact / Alt'Impact, Avocats sans frontières /
ASF Canada, Camris / RTI, BMK RH / BR Consulting, ADRA / Agra. Elles restent
séparées : un rapprochement flou serait une erreur métier.

### 6.4 Impact métier

Quatre clients affichés « dormants » étaient en réalité actifs :

| Client | Avant | Après |
|---|---|---|
| Humanité et Inclusion | dernière activité 06/05/2024 | **26/11/2026** |
| SOS Villages d'Enfants Mali | 07/06/2024 | **26/11/2026** |
| Agra Mali | 02/08/2023 | **23/09/2026** |
| CABINET ITM SARL | 16/09/2025 | **12/11/2026** |

Les autres cas restants sont de vrais silences (Santé Monde 223 j, Médecins du
Monde 114 j, GLOBAL RH PLUS fermé depuis 380 j).

### 6.5 Limites connues

- **4 997 offres sans employeur** dans l'archive : le champ `employer` est
  vide dans l'API source. Elles ne peuvent pas être rattachées à un client.
- **12 clients confidentiels** (« Une Société de la place », « La filiale d'un
  Groupe multinational industriel »…) : 308+ interactions dont l'employeur est
  masqué par le site. Ce sont de vrais clients qui paient : ils **restent dans
  le portefeuille**. On évite seulement de fusionner leurs libellés entre eux
  automatiquement.
- **27 doublons de `reference_id`** (sur 15 394 lignes) gonflent légèrement
  certains volumes. La table appartient à `postgres` : le nettoyage se fera
  dans la couche Silver (Phase 2), avec une contrainte d'unicité.
- **1 date illisible** (`date_publication` vide).

### 6.6 Relancer l'audit

```powershell
.\.venv\Scripts\python.exe audit_data_quality.py
```

## 7. Limite connue / étape suivante

Le sync actif (`run_sync_jobs`) lit encore **une seule page** de
`/jobs/search`. L'archive, elle, est complète. La prochaine étape propre est
de planifier `scrape_jobs_archive.py` (quotidien) et de le brancher sur n8n,
puis de passer à la Phase 1 (Contract 360).
