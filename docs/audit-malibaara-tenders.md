# Audit des sources Malibaara — appels d'offres

**Date :** 17/11/2026
**Périmètre :** page `/tenders/search`, API live, archive des appels d'offres (AO) et archive des offres d'emploi.
**But :** vérifier ce que le site expose réellement, et ce que l'import SegmentAI en conserve.

---

## 1. Ce que la page affiche

- La page annonce **« Affichage de 42 appels d'offres »**, sans pagination.
- Fenêtre couverte : publications du **30/09/2026 au 16/11/2026**.
- Dates limites : du **02/11/2026 au 12/12/2026**.
- **19 des 42 AO sont déjà clôturés** : la page n'est pas un filtre « actifs », c'est une fenêtre glissante.
- La page est une SPA : elle a affiché un écran vide lors d'un chargement, puis s'est rendue correctement après rechargement. **L'API est la source fiable, pas le texte de la page.**

## 2. Les API réellement utilisées

| Endpoint | Contenu | Volume | Champs |
|---|---|---|---|
| `GET malibaara-services.com/tenders/search?includeDescription=true` | AO de la fenêtre courante | **42** | 27 champs, dont description HTML |
| `GET malibaara-services.com/Tenders/archive/list` | index historique des AO | **2 941** (2015 → 2026) | 5 champs seulement |
| `GET malibaara-services.com/tenders/archive/details/{tenderNumber}` | fiche complète d'un AO archivé | 1 requête / AO | 15 champs, dont description, date limite, catégorie, ville, employeur |
| `GET malibaara-services.com/jobs/archive/list` | index historique des offres | **15 382** | 5 champs |
| `GET malibaara-services.com/jobs/archive/details/{jobNumber}` | fiche complète d'une offre | 1 requête / offre | description, date limite, catégorie, ville, employeur… |

> L'endpoint `archive/details` n'est pas documenté dans l'interface. Il fonctionne pour les AO archivés (ex. `1000` → 2015, `4041` → 2026) mais renvoie **500** pour un AO encore actif (ex. `4074`).

## 3. Écart avec l'import SegmentAI

### AO actifs (`scrape_tender_details.py` → `tenders`)

L'import ne conserve que : `url, organization, category, city, publication_date, deadline`.
Il jette notamment :

| Champ disponible | Exemple | Conséquence |
|---|---|---|
| `tenderNumber` / `tenderId` | `4074` / UUID | pas de clé stable, doublons |
| `title` | objet de l'AO | la table `tenders` n'a pas de titre |
| `shortDescription` | 298 caractères | pas d'aperçu |
| `description` | 1 136 mots en moyenne, jusqu'à 9 742 | perte du budget, des lots, des cautions |
| `applicationEmail` | 42/42 renseigné | impossible de postuler depuis l'outil |
| `companyId` | UUID employeur | pas de jointure fiable avec les organisations |
| contacts e-mail / téléphone | avec drapeaux de visibilité | pas de fiche employeur |
| `imageUrl` | 34/42 | pas de logo |
| dates ISO | `2026-11-16T15:18:34` | stockées en texte français |

### AO archivés (`scrape_tenders_archive.py` → `tenders_archive`)

L'import ne conserve que : `reference_id, titre, date_publication, organisation`.
Il **jette `id`, `closingDate`, `category`, `location`, `description`, `employer`**.

Sur un échantillon stratifié de **40 AO archivés (2016 → 2026)** :

| Donnée | Présence | Remarque |
|---|---|---|
| Description réelle (> 40 mots) | **38/40 (95 %)** | ~898 mots en moyenne, max 7 678 |
| Date limite valide | **37/40 (92,5 %)** | 3 dates `0001-01-01` à traiter comme nulles |
| Catégorie | **40/40** |  |
| Ville | **40/40** |  |
| Employeur détaillé | **27/40** | sinon le nom reste dans l'index |
| E-mail de candidature | **0/40** | l'archive ne le fournit pas |
| Mention budget / montant / FCFA | **17/40 (42,5 %)** | extractible de la description |

### Volume

- Archive AO : **2 941** entrées, **2 931** uniques (10 doublons stricts).
- Archive offres : **15 382** entrées, **15 354** uniques (27 doublons, 1 entrée sans numéro).
- Total : **18 285 fiches uniques**, contre **11 806 faits** annoncés dans le rapport.
- Le dédoublonnage ne suffit pas à expliquer l'écart : il reste un **sous-comptage d'environ 6 500 faits**.

## 4. Les cinq manques, par ordre d'impact

1. **La date limite des AO archivés** — disponible pour ~92 % des fiches, jamais importée. C'est la donnée qui rend possible un calendrier d'échéances.
2. **Les descriptions** — ~900 mots par AO, absentes du schéma. Elles contiennent le budget (42 %), les lots (24 % des AO actifs), les cautions (76 %), les conditions et les pièces à fournir.
3. **L'identité employeur** — `companyId` / `employer.id` permet de relier un AO à une organisation ; aujourd'hui, seul un nom libre est stocké.
4. **Les clés et les dates** — `tenderNumber` est la clé stable ; les dates ISO existent mais sont converties en texte français.
5. **Le volume** — 2 941 AO et 15 382 offres sont accessibles ; l'import n'en exploite qu'une partie et jette l'essentiel de leur contenu.

## 5. Pièges à éviter

- **Fuite de données** : la fiche archive renvoie un objet `employer` contenant un champ `password` (observé sur 25/40 fiches). **Ne jamais stocker cet objet tel quel** : n'importer que `companyName`, `id`, `email`, téléphones et `logoUrl`.
- **Confidentialité** : `showEmailAddress` et `showPhoneNumber` sont à `false` sur les AO actifs. Utiliser `applicationEmail` (public) et respecter les drapeaux.
- **`applicationEmail` absent de l'archive** : ne pas construire un parcours « postuler » sur l'historique.
- **`type` toujours `null`** dans l'API live : ne pas l'utiliser pour distinguer national / international.
- **`pager` toujours `null`** : la recherche ne pagine pas ; ne pas boucler sur des pages inexistantes.
- **Endpoint archive `details`** : 500 sur un AO actif ou inexistant ; prévoir un fallback et un cache.
- **SPA** : le texte de la page peut être vide au chargement ; un scraper Playwright qui lit `body.innerText` peut écrire 0 ligne sans erreur.

## 6. Backfill recommandé

1. Lire `Tenders/archive/list` (2 941 entrées) et `Jobs/archive/list` (15 382).
2. Pour chaque `tenderNumber` / `jobNumber`, appeler `archive/details/{num}` avec une concurrence modérée (4–6), un cache et des retries sur 429/5xx.
3. Normaliser : `tender_number` en clé, dates ISO, `closing_date` en `DATE`, catégorie et ville en texte, `employer_id` séparé.
4. Stocker la description brute (HTML) en bronze, et une version texte en silver.
5. Extraire budget, lots, caution et pièces demandées avec un score de confiance ; validation humaine sous le seuil.
6. Mesurer la couverture : % de fiches avec date limite, description, employeur, budget extrait.

**Ordre de grandeur :** 18 285 fiches uniques (18 323 entrées d'index), dont ~95 % avec une description exploitable. C'est le vrai gisement « variété » du produit — et il est déjà accessible sans scraping HTML.

## 7. Mise en œuvre : `backend/backfill_malibaara.py`

Le script applique le backfill sans Playwright : lecture des index, appel des fiches détail, cache local, reprise, retries sur 429/5xx.

```powershell
py -3 backend\backfill_malibaara.py --kind both --workers 6 --out data\backfill
py -3 backend\check_backfill.py --dir data\backfill
```

**Sorties**

- `tenders.jsonl` / `jobs.jsonl` : un objet par fiche, UTF-8, 29 champs ;
- `coverage.json` : volumes, taux de remplissage, erreurs, étiquettes de montants, méthodes de comptage des lots ;
- `.cache/malibaara/{tenders,jobs}/` : fiches détail assainies (jamais de `password`).

**Correspondance avec les tables existantes**

| JSONL | Table / colonne |
|---|---|
| `number` | `reference_id` |
| `title` | `titre` |
| `posted_date` | `date_publication` |
| `employer.companyName` | `organisation` |
| `closing_date` | nouvelle colonne `date_limite` |
| `category` / `location` | nouvelles colonnes `categorie` / `ville` |
| `description_text` | nouvelle colonne `description` |

**Contrôles déjà passés (échantillons)**

| Échantillon | Fiches | Erreurs | Date limite valide | Description | Employeur | Budget | Lots |
|---|---:|---:|---:|---:|---:|---:|---:|
| 100 AO récents | 100 | 0 | 99 % (1 suspecte) | 92 % | 100 % | 1 % | 26 % |
| 12 AO 2015-2016 | 12 | 0 | 91,7 % | 100 % | 8,3 % | 8,3 % | 25 % |
| 10 offres d'emploi | 10 | 0 | 100 % | 100 % | 100 % | — | — |

Aucun `password`, aucune date non ISO, aucun doublon sur ces échantillons.

**Deux limites à assumer**

1. **Le budget est rarement publié** (1 % sur les AO récents). Les montants trouvés sont surtout des cautions, frais de dossier et seuils financiers, désormais étiquetés comme tels. La valeur contractuelle doit venir des contrats internes, pas des AO publics.
2. **L'archive ne fournit aucun e-mail de candidature** (0 %). Les 42 AO actifs l'ont à 100 % via `/tenders/search` : c'est un flux distinct, à importer séparément.

Le comptage des lots n'est renseigné que lorsqu'il est fiable (`identifiants`, `total déclaré`, `lot unique`) ; en cas de liste ambiguë par région, le script renvoie `0` avec `lots_method: null` plutôt qu'un faux total.

### Résultat du backfill complet (17/11/2026)

| Indicateur | Appels d'offres | Offres d'emploi |
|---|---:|---:|
| Entrées d'index | 2 941 | 15 382 |
| Doublons ignorés | 10 | 27 |
| Fiches uniques écrites | **2 931** | **15 354** |
| Fiches détail récupérées | 2 931 (100 %) | 15 354 (100 %) |
| Erreurs | **0** | **0** |
| Date limite valide | 95,4 % (+0,9 % déduite) | 93,4 % (+0,9 % déduite) |
| Date limite suspecte | 1,3 % | 0,8 % |
| Description ≥ 20 mots | 92,5 % | 96,3 % |
| Employeur nommé | 68,2 % | 67,5 % |
| Budget étiqueté | 4,6 % | 0,4 % |
| Lots identifiés | 25,6 % | 0,2 % |
| Caution mentionnée | 15,8 % | 0,6 % |

Volumes : **57,9 Mo** pour les AO, **243,8 Mo** pour les offres. Le contrôle `check_backfill.py` est passé : 0 doublon, 0 `password`, 0 clé employeur hors whitelist, 0 date non ISO.

Anomalies de date limite conservées et flaggées : **38 AO** (16 avant 2000, 22 avant publication) et **120 offres** (21 avant 2000, 95 avant publication, 4 à plus de deux ans).

Montants étiquetés côté AO : 446 frais de dossier, 375 cautions, 285 budgets, 169 seuils financiers, 23 prix, 126 autres. Autrement dit, **le budget explicite reste l'exception** : la valeur contractuelle doit être sourcée dans les contrats Malibaara, pas dans les avis publics.
