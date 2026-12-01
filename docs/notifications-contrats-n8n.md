# Notification des échéances de contrats (n8n + email)

> Objectif : prévenir les commerciaux avant qu'un contrat arrive à échéance ou
> expire, sans qu'ils aient à ouvrir l'application.

## Architecture

```
Cron n8n (quotidien 08:00)
   → HTTP Request  GET /api/contrats/echeances
   → Code (construit l'email HTML)
   → Email (SMTP) → commerciales@…
```

Le backend est la **source unique de vérité** : n8n ne calcule rien, il lit
l'endpoint et envoie.

## 1. Endpoint

`GET /api/contrats/echeances?seuil=90`

Retourne les contrats dont l'échéance est dépassée ou sous `seuil` jours,
triés par urgence (les expirés d'abord). Chaque ligne contient
`jours_restants` (négatif si expiré), `valeur_estimee`, `confidentiel`.

## 2. Workflow n8n

Le fichier prêt à importer est `docs/n8n/notifier-contrats-echeances.json`.

Import dans n8n : **Workflows → ⋯ → Import from File**, ou copiez le JSON
dans un nouveau workflow.

### À configurer avant activation

1. **Heure du Cron** — nœud « Tous les matins à 8h » → *Trigger Times*.
   La valeur par défaut du fichier est quotidien ; ajustez l'heure.
2. **Adresses** — nœud « Envoyer aux commerciales » :
   - `fromEmail` : expéditeur autorisé (ex. `no-reply@malibaara.com`).
   - `toEmail` : liste des commerciaux (séparés par des virgules si plusieurs).
3. **Credentials SMTP** — créez une credential de type **SMTP** dans n8n
   (hôte, port, utilisateur, mot de passe), puis sélectionnez-la sur le nœud
   email (champ *Credential for SMTP*).
4. **URL de l'API** — le nœud HTTP pointe sur `http://127.0.0.1:8000`. Si n8n
   tourne ailleurs (Docker, autre machine), remplacez par l'URL accessible.

### Déroulé du workflow

| Nœud | Rôle |
|---|---|
| `scheduleTrigger` | déclenche tous les jours |
| `httpRequest` | `GET /api/contrats/echeances` |
| `code` | transforme la liste en email HTML (lignes « client — J-N — valeur ») |
| `emailSend` | envoie l'email (HTML) via SMTP |

### Résultat type

```
Objet : Contrats à traiter — 4 échéance(s), 16,8 M FCFA

  IRC — J-47 — 9,4 M FCFA
  Société des Mines de Komana — J-49 — 2,6 M FCFA
  Embassy of the United States of America — J-62 — 2,5 M FCFA
  Mali Assistance Services (MAS) (confidentiel) — J-83 — 2,2 M FCFA
```

## Alternative : SMS / Slack / Teams

Le même endpoint alimente n'importe quel canal. Remplacez seulement le nœud
final :

- **SMS** → nœud `sms77` ou un webhook vers votre passerelle ;
- **Slack/Teams** → nœud `slack` / `microsoftTeams` (message markdown) ;
- **WhatsApp** → nœud `httpRequest` vers l'API de votre fournisseur.

La logique « qui est à risque et pour combien » reste dans le backend ; n8n ne
fait que distribuer.

## Point de vigilance

L'email part **tous les jours**, y compris si un contrat est déjà expiré depuis
longtemps. Pour ne signaler que les nouveautés, on peut ajouter un filtre
(ne notifier qu'à J-90, J-60, J-30 et à l'expiration) — évolution à décider
avec la direction.
