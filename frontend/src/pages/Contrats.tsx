import { useEffect, useMemo, useState } from "react";
import axios from "axios";
import { Link } from "react-router-dom";
import { Search } from "lucide-react";

import MainLayout from "../layouts/MainLayout";
import { apiUrl } from "../lib/api";
import { formatCompactFcfa, formatFcfa } from "../components/risk/formatters";

interface Contrat {
  nom_contrat: string;
  organisation: string;
  type: string;
  objet: string;
  confidentiel: boolean;
  date_debut: string | null;
  date_fin: string | null;
  jobs_3ans: number;
  tenders_3ans: number;
  jobs_12m: number;
  tenders_12m: number;
  valeur_estimee: number;
  source_valeur: string;
  statut: string;
  note: string | null;
  jours_restants: number | null;
  taux_consommation: number | null;
  sous_consommation: boolean;
  sur_consommation: boolean;
}

interface SansContrat {
  organisation: string;
  total_interactions: number;
  derniere_activite: string | null;
}

// Badge de statut (fait de gestion), indépendant de la date de fin.
function statutBadge(statut: string): { label: string; className: string } {
  switch (statut) {
    case "actif":
      return { label: "Actif", className: "bg-emerald-100 text-emerald-700" };
    case "renouvele":
      return { label: "Renouvelé", className: "bg-blue-100 text-blue-700" };
    case "resilie":
      return { label: "Résilié", className: "bg-red-100 text-red-700" };
    case "expire":
      return { label: "Expiré", className: "bg-slate-200 text-slate-700" };
    default:
      return { label: statut, className: "bg-slate-100 text-slate-600" };
  }
}

// Libellé d'échéance, tenant compte du statut : un contrat reconduit ou
// résilié n'est plus « expiré » à relancer. Rouge si expiré, orange si sous
// 60 jours, vert au-delà. Un contrat sans date est une anomalie.
function echeance(contrat: Contrat): {
  label: string;
  dot: string;
  text: string;
} {
  if (contrat.statut === "renouvele") {
    return { label: "Renouvelé", dot: "bg-blue-500", text: "text-blue-700" };
  }

  if (contrat.statut === "resilie") {
    return { label: "Résilié", dot: "bg-red-500", text: "text-red-700" };
  }

  const jours = contrat.jours_restants;

  if (jours === null) {
    return {
      label: "Sans date",
      dot: "bg-slate-400",
      text: "text-slate-600",
    };
  }

  if (jours < 0) {
    return {
      label: `Expiré (${Math.abs(jours)} j)`,
      dot: "bg-red-500",
      text: "text-red-700",
    };
  }

  if (jours <= 60) {
    return { label: `J-${jours}`, dot: "bg-orange-400", text: "text-orange-700" };
  }

  if (jours <= 90) {
    return { label: `J-${jours}`, dot: "bg-yellow-400", text: "text-yellow-700" };
  }

  return {
    label: `J-${jours}`,
    dot: "bg-emerald-500",
    text: "text-emerald-700",
  };
}

type Filtre = "tous" | "echeance" | "expire" | "confidentiel" | "sanscontrat";

export default function Contrats() {
  const [contrats, setContrats] = useState<Contrat[]>([]);
  const [sansContrat, setSansContrat] = useState<SansContrat[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [filtre, setFiltre] = useState<Filtre>("tous");
  const [query, setQuery] = useState("");
  const [selection, setSelection] = useState<string | null>(null);

  useEffect(() => {
    axios
      .get<Contrat[]>(apiUrl("/api/contrats"))
      .then((response) => {
        setContrats(response.data);
        setSelection(response.data[0]?.nom_contrat ?? null);
        setError(null);
      })
      .catch(() => setError("Impossible de charger les contrats."))
      .finally(() => setLoading(false));

    axios
      .get<SansContrat[]>(apiUrl("/api/contrats/sans-contrat"))
      .then((response) => setSansContrat(response.data))
      .catch(() => {
        /* la liste des prospects est secondaire : on ne bloque pas l'écran */
      });
  }, []);

  const trie = useMemo(
    () =>
      [...contrats].sort((a, b) => {
        const da = a.jours_restants ?? Number.MAX_SAFE_INTEGER;
        const db = b.jours_restants ?? Number.MAX_SAFE_INTEGER;
        return da - db;
      }),
    [contrats],
  );

  const affiches = useMemo(() => {
    const recherche = query.trim().toLowerCase();

    return trie.filter((c) => {
      if (filtre === "echeance")
        return c.jours_restants !== null && c.jours_restants >= 0 && c.jours_restants <= 90;
      if (filtre === "expire")
        return c.jours_restants !== null && c.jours_restants < 0;
      if (filtre === "confidentiel") return c.confidentiel;
      if (recherche)
        return c.organisation.toLowerCase().includes(recherche);
      return true;
    });
  }, [trie, filtre, query]);

  const stats = useMemo(() => {
    const aEcheance = trie.filter(
      (c) => c.jours_restants !== null && c.jours_restants >= 0 && c.jours_restants <= 90,
    );

    return {
      total: trie.length,
      valeurTotale: trie.reduce((s, c) => s + c.valeur_estimee, 0),
      aEcheance: aEcheance.length,
      valeurARisque: aEcheance.reduce((s, c) => s + c.valeur_estimee, 0),
      sansContrat: sansContrat.length,
    };
  }, [trie, sansContrat]);

  const selectionContrat =
    contrats.find((c) => c.nom_contrat === selection) ?? null;

  const filtres: { id: Filtre; label: string }[] = [
    { id: "tous", label: "Tous" },
    { id: "echeance", label: "Échéance ≤ 90 j" },
    { id: "expire", label: "Expirés" },
    { id: "confidentiel", label: "Confidentiels" },
    { id: "sanscontrat", label: `Sans contrat (${stats.sansContrat})` },
  ];

  return (
    <MainLayout>
      <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-3xl font-bold sm:text-4xl">Contrats</h1>
          <p className="mt-2 text-slate-500">
            Échéances des contrats de publication · valeurs <b>estimées</b>
          </p>
        </div>
      </div>

      {/* Santé du portefeuille de contrats */}
      <div className="mb-6 grid grid-cols-2 md:grid-cols-3 lg:grid-cols-5 gap-4">
        <div className="bg-white rounded-xl p-4 shadow-sm">
          <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">
            Contrats
          </p>
          <p className="text-3xl font-bold mt-2 tabular-nums">{stats.total}</p>
        </div>

        <div className="bg-white rounded-xl p-4 shadow-sm">
          <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">
            Valeur estimée (3 ans)
          </p>
          <p className="text-3xl font-bold mt-2 tabular-nums">
            {formatCompactFcfa(stats.valeurTotale)}
          </p>
        </div>

        <div className="bg-white rounded-xl p-4 shadow-sm">
          <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">
            Échéance ≤ 90 j
          </p>
          <p className="text-3xl font-bold mt-2 tabular-nums text-orange-600">
            {stats.aEcheance}
          </p>
        </div>

        <div className="bg-white rounded-xl p-4 shadow-sm">
          <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">
            Valeur à risque 90 j
          </p>
          <p className="text-3xl font-bold mt-2 tabular-nums text-red-600">
            {formatCompactFcfa(stats.valeurARisque)}
          </p>
        </div>

        <div className="bg-white rounded-xl p-4 shadow-sm">
          <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">
            Sans contrat
          </p>
          <p className="text-3xl font-bold mt-2 tabular-nums text-purple-600">
            {stats.sansContrat}
          </p>
          <p className="text-xs text-slate-500 mt-1">prospects à qualifier</p>
        </div>
      </div>

      {error && (
        <div className="mb-4 rounded-lg bg-red-50 border border-red-200 text-red-700 text-sm p-3">
          {error}
        </div>
      )}

      {filtre === "sanscontrat" && (
        <div className="overflow-hidden rounded-xl bg-white shadow-sm">
          <div className="border-b border-slate-100 px-4 py-3">
            <p className="text-sm text-slate-500">
              <b>{stats.sansContrat}</b> client(s) actif(s) sans contrat —
              prospects à qualifier.
            </p>
          </div>
          <ul className="max-h-[70vh] divide-y divide-slate-100 overflow-y-auto">
            {sansContrat.map((client) => (
              <li
                key={client.organisation}
                className="flex items-center justify-between gap-3 p-4"
              >
                <div className="min-w-0">
                  <p className="truncate font-medium text-slate-900">
                    {client.organisation}
                  </p>
                  <p className="text-xs text-slate-500">
                    Dernière activité : {client.derniere_activite ?? "—"}
                  </p>
                </div>
                <div className="shrink-0 text-right">
                  <p className="font-semibold tabular-nums">
                    {client.total_interactions}
                  </p>
                  <p className="text-xs text-slate-500">interactions</p>
                </div>
                <Link
                  to={`/clients/${encodeURIComponent(client.organisation)}`}
                  className="shrink-0 rounded-lg bg-slate-900 px-3 py-1 text-sm text-white transition hover:bg-slate-700"
                >
                  Voir
                </Link>
              </li>
            ))}
          </ul>
        </div>
      )}

      {/* Split : liste à gauche, détail à droite */}
      {filtre !== "sanscontrat" && (
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* LISTE */}
        <div className="lg:col-span-1">
          <div className="mb-3 flex flex-wrap gap-2">
            {filtres.map((f) => (
              <button
                key={f.id}
                type="button"
                onClick={() => setFiltre(f.id)}
                className={`rounded-full px-3 py-1.5 text-sm font-medium transition ${
                  filtre === f.id
                    ? "bg-slate-900 text-white"
                    : "bg-white text-slate-600 hover:bg-slate-200"
                }`}
              >
                {f.label}
              </button>
            ))}
          </div>

          <div className="mb-3 flex items-center gap-3 rounded-xl bg-white p-3 shadow-sm">
            <Search size={18} className="text-slate-400" />
            <input
              type="text"
              value={query}
              placeholder="Rechercher…"
              className="w-full outline-none"
              onChange={(event) => setQuery(event.target.value)}
            />
          </div>

          <ul className="max-h-[70vh] divide-y divide-slate-100 overflow-y-auto rounded-xl bg-white shadow-sm">
            {loading && <li className="p-4 text-slate-500">Chargement…</li>}

            {!loading && affiches.length === 0 && (
              <li className="p-4 text-slate-500">Aucun contrat.</li>
            )}

            {affiches.map((contrat) => {
              const statut = echeance(contrat);
              const isActive = contrat.nom_contrat === selection;

              return (
                <li key={contrat.nom_contrat}>
                  <button
                    type="button"
                    onClick={() => setSelection(contrat.nom_contrat)}
                    className={`flex w-full items-center justify-between gap-3 p-4 text-left transition ${
                      isActive ? "bg-blue-50" : "hover:bg-slate-50"
                    }`}
                  >
                    <div className="min-w-0">
                      <p className="truncate font-medium text-slate-900">
                        {contrat.organisation}
                      </p>
                      {contrat.confidentiel && (
                        <span className="mt-1 inline-block rounded-full bg-purple-100 px-2 py-0.5 text-xs text-purple-700">
                          Confidentiel
                        </span>
                      )}
                    </div>

                    <div className="flex shrink-0 items-center gap-2">
                      <span
                        className={`text-sm font-semibold ${statut.text}`}
                      >
                        {statut.label}
                      </span>
                      <span
                        className={`h-2.5 w-2.5 rounded-full ${statut.dot}`}
                        aria-hidden="true"
                      />
                    </div>
                  </button>
                </li>
              );
            })}
          </ul>
        </div>

        {/* DÉTAIL */}
        <div className="lg:col-span-2">
          {selectionContrat ? (
            <div className="rounded-xl bg-white p-6 shadow-sm">
              <div className="flex flex-wrap items-start justify-between gap-4">
                <div>
                  <h2 className="text-2xl font-bold">
                    {selectionContrat.organisation}
                  </h2>
                  <p className="mt-1 text-sm text-slate-500">
                    {selectionContrat.nom_contrat}
                  </p>
                </div>

                <div className="flex flex-wrap items-center gap-2">
                  {selectionContrat.confidentiel && (
                    <span className="rounded-full bg-purple-100 px-3 py-1 text-sm font-semibold text-purple-700">
                      Confidentiel
                    </span>
                  )}
                  <span
                    className={`rounded-full px-3 py-1 text-sm font-semibold ${
                      statutBadge(selectionContrat.statut).className
                    }`}
                  >
                    {statutBadge(selectionContrat.statut).label}
                  </span>
                  {selectionContrat.sous_consommation && (
                    <span className="rounded-full bg-amber-100 px-3 py-1 text-sm font-semibold text-amber-700">
                      Sous-consommé
                    </span>
                  )}
                  {selectionContrat.sur_consommation && (
                    <span className="rounded-full bg-emerald-100 px-3 py-1 text-sm font-semibold text-emerald-700">
                      Sur-consommé
                    </span>
                  )}
                </div>
              </div>

              <div className="mt-6 grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-5">
                <div className="rounded-xl bg-slate-50 p-4">
                  <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                    Échéance
                  </p>
                  <p className="text-xl font-bold mt-1">
                    {selectionContrat.date_fin ?? "—"}
                  </p>
                  <p
                    className={`text-sm font-semibold ${
                      echeance(selectionContrat).text
                    }`}
                  >
                    {echeance(selectionContrat).label}
                  </p>
                </div>

                <div className="rounded-xl bg-slate-50 p-4">
                  <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                    Valeur estimée
                  </p>
                  <p className="text-xl font-bold mt-1 tabular-nums">
                    {formatCompactFcfa(selectionContrat.valeur_estimee)}
                  </p>
                  <p className="text-xs text-slate-400 mt-1">
                    {formatFcfa(selectionContrat.valeur_estimee)}
                  </p>
                </div>

                <div className="rounded-xl bg-slate-50 p-4">
                  <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                    Volume 3 ans
                  </p>
                  <p className="text-xl font-bold mt-1 tabular-nums">
                    {selectionContrat.jobs_3ans + selectionContrat.tenders_3ans}
                  </p>
                  <p className="text-xs text-slate-400 mt-1">
                    {selectionContrat.jobs_3ans} offres ·{" "}
                    {selectionContrat.tenders_3ans} AO
                  </p>
                </div>

                <div className="rounded-xl bg-slate-50 p-4">
                  <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                    Consommation 12 mois
                  </p>
                  {selectionContrat.taux_consommation !== null ? (
                    <>
                      <p
                        className={`text-xl font-bold mt-1 tabular-nums ${
                          selectionContrat.sous_consommation
                            ? "text-amber-600"
                            : selectionContrat.sur_consommation
                              ? "text-emerald-600"
                              : ""
                        }`}
                      >
                        {selectionContrat.taux_consommation} %
                      </p>
                      <p className="text-xs text-slate-400 mt-1">
                        {selectionContrat.jobs_12m} offres ·{" "}
                        {selectionContrat.tenders_12m} AO
                      </p>
                    </>
                  ) : (
                    <p className="text-xl font-bold mt-1 text-slate-400">—</p>
                  )}
                </div>

                <div className="rounded-xl bg-slate-50 p-4">
                  <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                    Source
                  </p>
                  <p className="text-xl font-bold mt-1">
                    {selectionContrat.source_valeur === "estimee_forfait"
                      ? "Forfait"
                      : "Volume"}
                  </p>
                  <p className="text-xs text-slate-400 mt-1">Estimé</p>
                </div>
              </div>

              <div className="mt-6 space-y-2 text-sm text-slate-600">
                <p>
                  <span className="font-medium text-slate-900">Période :</span>{" "}
                  {selectionContrat.date_debut ?? "—"} →{" "}
                  {selectionContrat.date_fin ?? "—"}
                </p>
                <p>
                  <span className="font-medium text-slate-900">Type :</span>{" "}
                  {selectionContrat.type} · {selectionContrat.objet}
                </p>
                {selectionContrat.note && (
                  <p>
                    <span className="font-medium text-slate-900">Note :</span>{" "}
                    {selectionContrat.note}
                  </p>
                )}
              </div>

              <div className="mt-6">
                <Link
                  to={`/clients/${encodeURIComponent(selectionContrat.organisation)}`}
                  className="inline-block rounded-lg bg-slate-900 px-4 py-2 text-sm font-medium text-white transition hover:bg-slate-700"
                >
                  Voir la fiche client
                </Link>
              </div>
            </div>
          ) : (
            <div className="rounded-xl bg-white p-6 shadow-sm text-slate-500">
              Sélectionnez un contrat dans la liste.
            </div>
          )}
        </div>
      </div>
      )}
    </MainLayout>
  );
}
