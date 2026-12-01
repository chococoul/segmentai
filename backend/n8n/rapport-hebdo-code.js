// Nœud « Code in JavaScript » du workflow n8n
// « Rapport Exécutif Hebdomadaire » (id 7xtJOtF2hVGzwd5G).
//
// À coller à la place du contenu actuel du nœud. Le nœud d'avant affichait des
// cumuls (« Jobs : 10 261 ») que personne ne peut relier à la semaine écoulée.
//
// Le backend expose désormais trois blocs :
//   report.periode      → la fenêtre exacte (7 jours glissants)
//   report.semaine      → ce qui a été publié et fait dans la fenêtre
//   report.portefeuille → l'état du portefeuille à la date du rapport
// Les blocs overview / churn / opportunities / insight restent disponibles.

const report = $input.first().json;

const semaine = report.semaine ?? {};
const periode = report.periode ?? {};
const publications = semaine.publications ?? {};
const portefeuille = report.portefeuille ?? {};
const churn = report.churn ?? {};
const opportunites = report.opportunities ?? [];

const valeur = (v) => (v === null || v === undefined || v === "" ? "—" : v);

const dateFr = (iso) => {
  if (!iso) return "—";

  const [annee, mois, jour] = String(iso).slice(0, 10).split("-").map(Number);

  if (!annee || !mois || !jour) return String(iso);

  return new Date(Date.UTC(annee, mois - 1, jour)).toLocaleDateString("fr-FR", {
    day: "numeric",
    month: "long",
    year: "numeric",
    timeZone: "UTC",
  });
};

const echapper = (texte) =>
  String(texte ?? "").replace(/[&<>"]/g, (caractere) => {
    const entites = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" };
    return entites[caractere];
  });

const pluriel = (nombre, singulier, plurielMot) =>
  `${nombre} ${Number(nombre) > 1 ? plurielMot : singulier}`;

const decimalFr = (valeurNombre) =>
  valeurNombre === null || valeurNombre === undefined
    ? "—"
    : String(valeurNombre).replace(".", ",");

let html = `
<h1>📊 Rapport Exécutif Hebdomadaire</h1>

<p><em>Semaine ${echapper(periode.libelle ?? "")}</em></p>

<h2>📥 Activité de la semaine</h2>

<ul>
<li>Publications : <b>${valeur(publications.total)}</b> — ${pluriel(publications.offres_emploi ?? 0, "offre d'emploi", "offres d'emploi")} et ${pluriel(publications.appels_offre ?? 0, "appel d'offres", "appels d'offres")}</li>
<li>Organisations qui ont publié : <b>${valeur(semaine.organisations)}</b></li>
<li>Nouveaux comptes détectés : <b>${valeur(semaine.nouvelles_organisations)}</b></li>
<li>Appels d'offres arrivant à échéance : <b>${valeur(semaine.appels_a_echeance)}</b></li>
<li>Relances enregistrées : <b>${valeur(semaine.relances)}</b></li>
<li>Campagnes envoyées : <b>${valeur(semaine.campagnes)}</b></li>
<li>Vérifications de veille : <b>${valeur(semaine.verifications)}</b>${
  semaine.fermetures_confirmees
    ? `, dont ${pluriel(semaine.fermetures_confirmees, "fermeture confirmée", "fermetures confirmées")}`
    : ""
}</li>
<li>Dernière collecte : <b>${dateFr(semaine.derniere_collecte)}</b> · ${valeur(semaine.fil_courant)} publications au fil</li>
</ul>

${
  Number(semaine.relances ?? 0) === 0
    ? `<p><em>Aucune relance n'a été enregistrée cette semaine : les opportunités ci-dessous n'ont pas encore été contactées.</em></p>`
    : ""
}

<h2>🗂️ Portefeuille suivi</h2>

<p>
<b>${valeur(portefeuille.organisations)}</b> organisations ·
${valeur(portefeuille.actifs)} actives ·
${valeur(portefeuille.a_relancer)} à relancer ·
${valeur(portefeuille.fermes)} fermées${
  portefeuille.actifs_ailleurs
    ? ` · ${portefeuille.actifs_ailleurs} publient ailleurs sans avoir repris ici`
    : ""
}
</p>

<h2>⚠️ Risques</h2>

<ul>
<li>Clients à risque : <b>${valeur(churn.risque_eleve)}</b></li>
<li>Clients VIP : <b>${valeur(churn.vip)}</b></li>
<li>Churn moyen des comptes ouverts : <b>${decimalFr(churn.churn_moyen)} %</b></li>
</ul>

<h2>🔥 Top Opportunités</h2>
`;

if (opportunites.length === 0) {
  html += `<p>Aucun compte ouvert à relancer.</p>`;
} else {
  html += `
<table border="1" cellpadding="8" style="border-collapse: collapse">
<tr>
<th>Organisation</th>
<th>Score</th>
<th>Priorité</th>
<th>Action</th>
</tr>
`;

  opportunites.forEach((item) => {
    html += `
  <tr>
    <td>${echapper(item.organisation)}</td>
    <td>${valeur(item.score_reactivation)}</td>
    <td>${echapper(item.priorite)}</td>
    <td>${echapper(item.action)}</td>
  </tr>`;
  });

  html += `
</table>
`;
}

html += `
<h2>🧠 Insight IA</h2>

<p>${echapper(
  report.insight
    ? report.insight.insight_sans_portefeuille ?? report.insight.insight
    : "",
)}</p>
`;

return [
  {
    json: {
      html,
    },
  },
];
