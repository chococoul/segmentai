# Laboratoire Big Data — Amdahl, skew, T(1)/T(P)

> Phase expérimentale, 01/12/2026 — branche `feature/bigdata-lab`
> Scripts : `backend/lab/bigdata/amdahl.py`, `skew.py`, `tp_engines.py`
> Corpus : `backend/lab/bigdata/dataset.py` — Résultats bruts : `backend/lab/bigdata/results/*.json`
> Machine : Intel i7-1165G7, **4 cœurs physiques / 8 logiques**, 15,4 Go de RAM, Windows 11

## 0. Dispositif commun

Les trois expériences partent des **mêmes 18 285 fiches réelles** (15 354 offres
+ 2 931 appels d'offres, 301,7 Mo de JSONL), lues depuis l'entrepôt DuckDB
(`main_silver.silver_event`, tenant `malibaara`), jamais depuis un jeu
synthétique.

| Élément | Choix | Raison |
|---|---|---|
| Unité de mesure | médiane de 3 à 10 exécutions, après échauffement | le minimum récompense un run chanceux, la moyenne subit les pics système |
| Corpus amplifié | réplication **uniforme** ×N | conserve les proportions réelles ; toute asymétrie ajoutée est signalée comme telle |
| Parallélisme | `local[P]`, `threads=P`, `P-1` workers PG | même définition de P dans les trois moteurs |
| Cache | chaud (fichiers et table en mémoire) | on mesure le calcul, pas le disque — sauf mention contraire |

Les JSON de résultats, les scripts et ce rapport sont versionnés ; les Parquet
amplifiés (`data/lab/`) sont des artefacts régénérables, ignorés par git.

---

## 1. Loi d'Amdahl — jusqu'où le parallélisme paie

### 1.1 Protocole

Les 301,7 Mo sont découpés en morceaux alignés sur les fins de ligne (4 morceaux
par processus, pour que le pool se rééquilibre). Chaque fiche subit le travail
réel de l'ingestion bronze : `json.loads`, normalisation du nom d'employeur,
lecture des dates, calcul de durée, agrégation. C'est du CPU, pas de l'attente.

T(1) est mesuré **dans un processus neuf à chaque tir**, sur le même découpage
que T(P). Ce détail n'est pas cosmétique : enchaîner plusieurs passages dans le
même processus Python fait passer la durée de 1,7 s à 5,5 s (fragmentation du
tas), ce qui donnerait une accélération apparente de 3× là où il n'y a qu'un
artefact de mesure.

### 1.2 Mesures

T(1) = **1,67 s** (tirs : 1,67 / 1,84 / 1,80), dont 0,18 s de lecture disque.

| P | phase carte | total | S = T(1)/carte | E = S/P | f (Karp-Flatt) |
|---|---|---|---|---|---|
| 1 | 1,67 s | 1,67 s | 1,00 | 1,00 | — |
| 2 | 0,94 s | 0,98 s | 1,78 | 0,89 | 0,13 |
| 4 | 0,58 s | 0,64 s | 2,88 | 0,72 | 0,13 |
| 8 | 0,55 s | 0,65 s | 3,06 | 0,38 | 0,23 |

Ajustement d'Amdahl : **f = 0,206**, RMSE 0,27, plafond théorique **4,9×**.

### 1.3 Lecture

**a) Le plateau est physique.** À P=4, le total est de 0,64 s ; à P=8, de
0,65 s. Quatre workers de plus n'apportent rien : les 8 processeurs logiques
sont 4 cœurs physiques vus à travers l'hyperthreading, qui partagent les mêmes
unités de calcul. Le bon réglage de production sur cette machine est `local[4]`,
et les trois expériences le confirmeront indépendamment.

**b) La fraction séquentielle est réelle.** f = 0,206 prédit 3,0× à P=8 ; la
mesure donne 3,06×. Le modèle tient. Ce qui reste séquentiel : lire et découper
les fichiers (0,18 s), fusionner les résultats partiels dans le processus
parent, et le coût de démarrage du pool.

**c) f augmente avec P (0,13 → 0,23).** C'est la critique classique du modèle à
un seul f : plus on parallélise, plus les coûts non modélisés pèsent (bande
passante mémoire partagée, cache L3, hyperthreading). L'ajustement global
(f = 0,206) est un compromis, pas une constante physique.

**d) L'efficacité s'effondre avant l'accélération.** E passe de 0,89 à 0,72 puis
0,38 : à P=8, la moitié du temps CPU est dépensée en coordination. C'est
l'argument chiffré contre le réflexe « plus de workers = plus rapide ».

---

## 2. Asymétrie des clés (skew) — et pourquoi le salting perd

### 2.1 Le constat réel

Sur les 18 285 fiches, la clé la plus fréquente n'est pas l'ambassade des
États-Unis (248 fiches) mais **la valeur absente** :

| Indicateur | Valeur |
|---|---|
| organisations distinctes (clé nulle comprise) | 672 |
| plus grosse clé | **5 924 fiches (32,4 %)** — `NULL` |
| médiane | 2 fiches |
| p90 / p99 | 28 / 342 |
| **max / médiane** | **2 962×** |
| organisations à 1 fiche | 302 |
| top 10 cumulé | 55,6 % |

C'est une asymétrie de production, pas un artefact de laboratoire : un tiers des
fiches n'a pas d'organisation renseignée, et un tiers des organisations n'a
qu'une seule fiche. La queue est longue, la tête est très lourde.

### 2.2 Le scénario contrôlé

À 18 285 lignes, Spark reste trop rapide pour que la surcharge se voie. Le
corpus est donc amplifié en deux temps, explicitement séparés :

- **×100 uniforme** → 1 828 500 fiches, proportions inchangées ;
- **+300 copies de la clé nulle** → 3 605 700 fiches, clé nulle à **65,7 %**.

Le second point est un scénario, pas une observation : il simule une production
où une clé par défaut domine. Il est étiqueté comme tel partout.

### 2.3 Mesures

`local[4]`, 32 partitions de shuffle, AQE désactivé (sinon Spark redécoupe les
partitions tout seul et masque l'effet mesuré).

| variante | T min | T médiane | partition max | ratio / médiane | gain (médianes) |
|---|---|---|---|---|---|
| `groupBy` naïf | 0,57 s | **0,77 s** | 2 379 400 | 74,4× | — |
| salting ×8 | 2,53 s | 2,91 s | 631 426 | 15,8× | 0,26× |
| salting ×32 | 1,80 s | 2,10 s | 265 520 | 2,5× | 0,37× |
| salting ×64 | 1,41 s | 1,43 s | 225 465 | 1,9× | 0,54× |
| **jointure naïve** | 2,96 s | 2,97 s | — | — | — |

### 2.4 Le salting équilibre, mais ralentit

Le salting fait exactement ce qu'on lui demande : la partition la plus grosse
passe de **74,4× la médiane à 1,9×**, et le gain suit (2,91 s → 1,43 s quand on
passe de 8 à 64 sels). Pourtant, **aucune variante ne bat le `groupBy` naïf**.

La raison est dans le plan d'exécution, pas dans les données : Spark
**pré-agrège avant le shuffle** (combine côté carte). Chaque tâche réduit ses
112 000 lignes à 672 avant d'envoyer quoi que ce soit ; le shuffle ne transporte
quasiment rien. Saler la clé ajoute une colonne, un dictionnaire plus large et
un **second étage d'agrégation** : on paie deux shuffles pour réparer un
déséquilibre qui ne coûtait déjà presque rien.

C'est un **résultat négatif assumé**. Le salting n'est pas une mauvaise
technique ; il répond à un coût qui n'existe pas à ce volume. Il se justifie
quand une tâche dure des minutes et qu'une partition bloquée fait tourner les
cœurs à vide.

### 2.5 La jointure, elle, paie vraiment

Une jointure tri-fusion **ne peut pas pré-agréger** : les 3,6 M de lignes
passent au shuffle, et la clé nulle tombe dans une seule partition pendant que
les 31 autres attendent. Mesure : **2,96 s**, soit **3,8× le `groupBy`** sur les
mêmes lignes, avec le broadcast désactivé (`spark.sql.autoBroadcastJoinThreshold
= -1`) — sans quoi la petite dimension serait diffusée et la jointure ne
shufflerait jamais.

C'est la démonstration du mécanisme : le skew coûte quand les lignes ne peuvent
pas être réduites avant le déplacement.

### 2.6 Limites

- Le scénario à 65,7 % de clé nulle est construit ; la réalité est à 32,4 %.
- Le salting de la jointure a été essayé hors protocole : il coûte plusieurs
  fois plus cher que la jointure naïve à ce volume, parce que la dimension doit
  elle-même être répliquée. Il n'a pas été retenu ; ce n'est pas une mesure
  publiée.
- Mesure sur 4 cœurs physiques : le déséquilibre serait plus visible sur une
  grappe, où une partition chaude immobilise une machine entière.

---

## 3. T(1)/T(P) — PostgreSQL vs DuckDB vs Spark

### 3.1 Protocole

Trois moteurs, **le même Parquet**, **la même requête SQL**, **les mêmes
1 828 500 lignes** (×100 uniforme, aucune asymétrie ajoutée) :

```sql
select organisation,
       count(*)                    as evenements,
       sum(unit_value)             as valeur,
       sum(unit_value * unit_value) as carres,
       avg(unit_value)             as moyenne,
       stddev_samp(unit_value)     as ecart_type
from <source>
group by organisation
order by evenements desc
limit 50
```

| Moteur | Stockage lu | Réglage de P |
|---|---|---|
| PostgreSQL 18.6 | table `public.lab_bigdata_events` (131 Mo) | `max_parallel_workers_per_gather = P-1` |
| DuckDB 2.0.1 | Parquet directement (3,5 Mo) | `SET threads = P` |
| Spark 4.3.0 | Parquet directement (3,5 Mo) | `local[P]` |

Trois précautions, sans lesquelles la mesure serait fausse :

1. **PostgreSQL refuse de paralléliser une petite table** par défaut
   (`parallel_setup_cost = 1000`). Les coûts sont annulés, et le nombre de
   workers **réellement lancés** est relevé dans `EXPLAIN (ANALYZE)`, pas
   seulement demandé.
2. **Spark ne découpe pas un fichier de 3,5 Mo** : une seule tâche, et P ne
   mesure rien. `spark.sql.files.maxPartitionBytes = 128 Ko` force 28
   partitions de lecture.
3. **Un `COPY` massif déclenche un checkpoint.** Mesurer juste après revient à
   mesurer le disque : les temps PostgreSQL dérivaient de 0,8 s à 2,4 s dans la
   même session. Le script attend 4 s après un chargement, puis échauffe.

Contrôle de cohérence : les trois moteurs doivent rendre les **mêmes 672
groupes**, sinon le script échoue.

### 3.2 Mesures

| P | PostgreSQL | DuckDB | Spark |
|---|---|---|---|
| 1 | 0,2645 s | 0,0419 s | 1,5851 s |
| 2 | 0,1855 s | 0,0238 s | 0,6599 s |
| 4 | **0,1521 s** | **0,0161 s** | 0,4816 s |
| 8 | 0,1769 s | 0,0313 s | **0,4708 s** |

Accélérations et efficacités :

| P | PG S / E | DuckDB S / E | Spark S / E |
|---|---|---|---|
| 2 | 1,43 / 0,71 | 1,76 / 0,88 | 2,40 / 1,20 |
| 4 | 1,74 / 0,44 | 2,60 / 0,65 | 3,29 / 0,82 |
| 8 | 1,50 / 0,19 | 1,34 / 0,17 | 3,37 / 0,42 |

Ajustement d'Amdahl par moteur : PG **f = 0,52** (plafond 1,9×), DuckDB
**f = 0,43** (2,3×), Spark **f = 0,09** (10,6×).

### 3.3 Lecture

**a) DuckDB est le plus rapide en absolu, de loin.** 42 ms contre 265 ms pour
PostgreSQL, soit **6,3×**, et 38× plus rapide que Spark. Ce n'est pas seulement
l'implémentation : DuckDB lit un Parquet colonne compressé de 3,5 Mo là où
PostgreSQL scanne une table ligne de 131 Mo. La comparaison est honnête à
condition de le dire — c'est « quelle réponse pour cette question, avec le
stockage naturel de chaque moteur », pas « même octets lus ».

**b) Spark est le seul à vraiment monter en charge.** 3,37× à P=8, f = 0,09.
Logique : son T(1) est dominé par des coûts fixes (planification, 28 tâches de
lecture séquencées sur un seul thread), donc il a beaucoup à gagner en
parallélisant. Un moteur rapide en mono-thread n'a, mécaniquement, rien à
gagner.

**c) Le superlinéaire de Spark à P=2 est un signal, pas une erreur.** S = 2,40
pour 2 threads donne E = 1,20 et un f de Karp-Flatt négatif. Ce n'est pas de la
magie : à P=1, la même quantité de travail est mal servie (une tâche après
l'autre), et passer à 2 threads divise le temps mural d'un étage qui n'était
pas efficace. Un f négatif est mathématiquement valide et signifie simplement
que le modèle d'Amdahl, calibré sur un T(1) surchargé, ne s'applique pas tel
quel.

**d) PostgreSQL plafonne à 3 workers, puis régresse.** 0,152 s à P=4, 0,177 s à
P=8 : ajouter 4 workers coûte 16 %. Le plan le confirme (`Gather Merge` +
`Finalize GroupAggregate`) : la lecture est parallélisée, mais la fusion et le
tri final restent séquentiels, et 7 workers sur 4 cœurs physiques se disputent
le même `shared_buffers` de 128 Mo. Le meilleur réglage est **3 workers**, ce
qui correspond exactement aux 4 cœurs physiques de la machine.

**e) DuckDB régresse aussi à P=8** (16 ms → 31 ms). Même cause, autre
manifestation : la requête est si courte que le coût de distribution des tâches
dépasse le travail utile, et l'hyperthreading n'ajoute aucun débit. La bonne
valeur est P=4.

**f) Les trois expériences donnent la même réponse matérielle.** Amdahl : 0,64 s
à P=4, 0,65 s à P=8. Skew : mesuré en `local[4]`. T(1)/T(P) : PG et DuckDB
régressent à P=8, Spark ne gagne plus rien (0,482 s → 0,471 s, soit 2 %). Sur
cette machine, **P=4 est l'optimum**, et c'est une propriété du matériel, pas
des bibliothèques.

---

## 4. Ce que les trois expériences disent ensemble

1. **La loi d'Amdahl n'est pas une abstraction** : f ≈ 0,2 sur une charge
   réelle, plafond 4,9×, et on l'atteint à 4 cœurs, pas à 8.
2. **L'asymétrie des données est réelle** (2 962× entre la tête et la médiane)
   mais son coût dépend du plan : nulle quand le moteur pré-agrège, forte quand
   il doit déplacer les lignes (jointure : 3,8×).
3. **Le choix du moteur dépend de la charge, pas d'un classement absolu.** Pour
   une agrégation ad hoc sur moins d'un million de lignes, DuckDB gagne de deux
   ordres de grandeur. Pour une charge qui doit monter en puissance sur
   plusieurs cœurs, Spark a la marge la plus large. PostgreSQL, déjà en place,
   reste à 1,7× — suffisant pour les volumes actuels du projet.
4. **Optimiser avant de mesurer est un piège.** Le salting, réflexe classique
   contre le skew, **ralentit** ici. La mesure a coûté deux minutes ; le réflexe
   aurait coûté de la complexité pour rien.

## 5. Limites générales

- **Un seul poste**, 4 cœurs physiques, Windows. Aucune conclusion ne s'étend
  directement à une grappe ; les rapports entre moteurs, eux, sont robustes.
- **Cache chaud** : on mesure le calcul, pas la bande passante disque. Un
  passage à froid est mesuré à part dans l'expérience 1 (0,18 s).
- **Corpus répliqué**, pas de croissance réelle : la réplication uniforme ne
  change pas les proportions, mais ne simule ni la variété des clés ni leur
  évolution.
- **Tailles de partition Spark fixées** (8 partitions de shuffle, 128 Ko de
  lecture) : un autre réglage donnerait d'autres chiffres. Le choix est
  documenté pour être reproductible, pas pour être optimal.
- **PostgreSQL en configuration par défaut** (`shared_buffers = 128 Mo`,
  `work_mem = 4 Mo`) : c'est volontaire, c'est le réglage que rencontre la
  majorité des installations. Un serveur réglé changerait son plafond, pas la
  conclusion sur les 4 cœurs.

## 6. Reproduction

Depuis `backend/` :

```powershell
.venv\Scripts\python.exe -m lab.bigdata.amdahl        # ~1 min
.venv\Scripts\python.exe -m lab.bigdata.skew          # ~3 min
.venv\Scripts\python.exe -m lab.bigdata.tp_engines    # ~3 min
```

Les résultats sont écrits dans `backend/lab/bigdata/results/`. L'expérience 3
crée une table de travail dans la base applicative ; elle peut être supprimée
après coup :

```sql
drop table if exists public.lab_bigdata_events;
```
