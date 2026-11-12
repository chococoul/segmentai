# File de vérification — quand « fermé » est une déduction

> Écran : `/veille`, section « File à vérifier ».
> Endpoint : `GET /api/verification-queue`.
> Preuves : table `organisation_verification` (aucun nouvel état).

## Le problème

La règle métier ferme un compte quand il n'a rien publié depuis 12 mois et
qu'aucune activité n'a été trouvée ailleurs. C'est une **déduction de
silence**. Aujourd'hui elle concerne 490 comptes sur 679 (72 % du portefeuille,
199 272 500 FCFA de CA historique), contre **1** fermeture prouvée.

Un taux de 72 % ne décrit pas le marché : il décrit notre couverture de veille.
Tant qu'on ne l'a pas mesuré, « fermé » ne doit pas être présenté comme un fait.

## Ce que fait la file

Elle liste les comptes `est_ferme_auto`, triés par CA historique. Pour chacun,
trois issues seulement, enregistrées comme preuve humaine datée :

| Issue | Résultat enregistré | Effet |
|---|---|---|
| Active | `actif_ailleurs` (ou `parti_concurrent`, `publie_ailleurs_site`) | sort de la file, revient dans les relances |
| Fermée | `ferme` | quitte la file, passe en « fermeture confirmée » |
| Rien trouvé | `inconnu` | reste dans la file, avec la date de la tentative |

Règle de saisie : **une preuve est obligatoire** pour « Active » et « Fermée »
(URL, date d'appel, nom de l'interlocuteur). « Rien trouvé » n'exige rien —
c'est une absence de résultat, pas une conclusion.

## Les deux passes, à ne pas confondre

1. **Valeur** — les 50 plus gros CA de la file. But : récupérer des comptes,
   pas mesurer la règle. Cet échantillon est biaisé vers les comptes dont on
   connaît encore l'activité.
2. **Mesure** — tirage aléatoire reproductible de 30 comptes
   (`?sample=30&seed=20261112`). But : estimer la part de vraies fermetures.

Précision honnête : 30 tirages donnent ±17 points à 95 %. Assez pour dire
« la règle se trompe massivement » ou « la règle tient », pas pour régler un
seuil à 5 points près. Si le résultat est ambigu, monter à 80–100 comptes.

## Règle de décision, fixée à l'avance

| Taux de fermetures confirmées | Décision |
|---|---|
| ≥ 80 % | la règle 12 mois est conservée telle quelle |
| 50–80 % | silence = signal faible : passer à 18–24 mois, baisser la confiance affichée |
| < 50 % | la règle n'est pas un indicateur de fermeture : repasser en « inconnu » et sortir du décompte |

Le taux se lit dans les preuves : `result = 'ferme'` sur des comptes
initialement `est_ferme_auto`. Il ne se calcule pas à partir des relances.

## Rejouer

```powershell
cd backend
.venv\Scripts\python.exe -c "from client_score import get_verification_queue as q; print(q(limit=5))"
```

```bash
curl "http://127.0.0.1:8000/api/verification-queue?limit=50"
curl "http://127.0.0.1:8000/api/verification-queue?sample=30&seed=20261112"
```

La graine est fixe : deux personnes obtiennent le même tirage le même jour.
Vérifier un compte modifie la population ; le tirage suivant peut donc
légèrement changer, c'est attendu.

## Ce que la file ne fait pas

- Elle n'appelle personne et ne scrape rien.
- Elle ne supprime aucun compte : une fermeture prouvée reste dans l'historique.
- Elle ne modifie pas la règle des 12 mois.
- Aucun compte n'est déclaré fermé sans source.
