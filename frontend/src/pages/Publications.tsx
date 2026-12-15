import { useEffect, useMemo, useState } from "react";
import axios from "axios";
import { ExternalLink, Search } from "lucide-react";
import { Link } from "react-router-dom";
import MainLayout from "../layouts/MainLayout";
import Spinner from "../components/ui/Spinner";
import { apiUrl } from "../lib/api";
import { formatPublicationType } from "../components/risk/formatters";

interface Publication {
  id: string;
  nom_entreprise: string;
  date_publication: string;
  date_iso: string | null;
  type_publication: string;
  secteur: string | null;
  ville: string | null;
  titre: string | null;
  montant_fcfa: number | null;
  echeance: string | null;
  echeance_iso: string | null;
  statut: "ouvert" | "cloture" | "inconnu" | null;
  source_url: string | null;
}

const STATUT_LABEL: Record<string, string> = {
  ouvert: "Ouvert",
  cloture: "Clôturé",
  inconnu: "Échéance inconnue",
};

const STATUT_CLASS: Record<string, string> = {
  ouvert: "bg-emerald-100 text-emerald-700",
  cloture: "bg-slate-200 text-slate-600",
  inconnu: "bg-amber-100 text-amber-700",
};

export default function Publications() {
  const [publications, setPublications] = useState<Publication[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [search, setSearch] = useState("");
  const [typeFilter, setTypeFilter] = useState("Tous");
  const [hideClosed, setHideClosed] = useState(false);

  useEffect(() => {
    axios
      .get<Publication[]>(apiUrl("/api/publications?limit=300"))
      .then((response) => {
        setPublications(response.data);
        setError(null);
      })
      .catch(() => setError("Impossible de charger les publications."))
      .finally(() => setLoading(false));
  }, []);

  const counts = useMemo(() => {
    const offres = publications.filter(
      (pub) => pub.type_publication !== "appel_offre",
    ).length;
    const appels = publications.length - offres;
    const appelsOuverts = publications.filter(
      (pub) => pub.type_publication === "appel_offre" && pub.statut === "ouvert",
    ).length;
    return { total: publications.length, offres, appels, appelsOuverts };
  }, [publications]);

  const searchTerm = search.trim().toLowerCase();

  const filteredPublications = publications.filter((pub) => {
    const haystack = [
      pub.nom_entreprise,
      pub.secteur,
      pub.ville,
      pub.titre,
      formatPublicationType(pub.type_publication),
    ]
      .filter(Boolean)
      .join(" ")
      .toLowerCase();

    const searchMatch = haystack.includes(searchTerm);

    const typeMatch =
      typeFilter === "Tous" || pub.type_publication === typeFilter;

    const closedMatch = !(hideClosed && pub.statut === "cloture");

    return searchMatch && typeMatch && closedMatch;
  });

  return (
    <MainLayout>
      <h1 className="mb-2 text-3xl font-bold sm:text-4xl">Publications</h1>

      <p className="text-slate-500 mb-6">
        Suivi des offres d'emploi et appels d'offres publiés sur Malibaara.
      </p>

      <div className="grid grid-cols-2 md:grid-cols-4 gap-4 mb-6">
        <div className="bg-white rounded-xl p-4 shadow-sm">
          <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">
            Offres d'emploi
          </p>
          <p className="text-3xl font-bold mt-2 tabular-nums">{counts.offres}</p>
        </div>

        <div className="bg-white rounded-xl p-4 shadow-sm">
          <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">
            Appels d'offres
          </p>
          <p className="text-3xl font-bold mt-2 tabular-nums">{counts.appels}</p>
        </div>

        <div className="bg-white rounded-xl p-4 shadow-sm">
          <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">
            Appels ouverts
          </p>
          <p className="text-3xl font-bold mt-2 tabular-nums text-emerald-600">
            {counts.appelsOuverts}
          </p>
          <p className="text-xs text-slate-500 mt-1">échéance non dépassée</p>
        </div>

        <div className="bg-white rounded-xl p-4 shadow-sm">
          <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">
            Organisations
          </p>
          <p className="text-3xl font-bold mt-2 tabular-nums">
            {new Set(publications.map((pub) => pub.nom_entreprise)).size}
          </p>
        </div>
      </div>

      <div className="bg-white p-4 rounded-xl shadow-sm mb-4 flex items-center gap-3">
        <Search size={18} />

        <input
          type="text"
          value={search}
          onChange={(event) => setSearch(event.target.value)}
          placeholder="Rechercher une organisation, un secteur, une ville…"
          className="w-full outline-none"
        />
      </div>

      <div className="flex flex-wrap items-center gap-3 mb-6">
        <select
          value={typeFilter}
          onChange={(event) => setTypeFilter(event.target.value)}
          className="bg-white p-3 rounded-xl shadow-sm"
        >
          <option value="Tous">Tous types</option>
          <option value="offre_emploi">Offres d'emploi</option>
          <option value="appel_offre">Appels d'offres</option>
        </select>

        <label className="inline-flex items-center gap-2 bg-white px-3 py-3 rounded-xl shadow-sm text-sm text-slate-600">
          <input
            type="checkbox"
            checked={hideClosed}
            onChange={(event) => setHideClosed(event.target.checked)}
          />
          Masquer les appels d'offres clôturés
        </label>
      </div>

      <div className="mb-4 flex flex-wrap gap-4 text-sm text-slate-500">
        <span>{filteredPublications.length} publications affichées</span>
        <span>
          {counts.offres} offres d'emploi · {counts.appels} appels d'offres
        </span>
      </div>

      {error && (
        <div className="mb-4 rounded-lg bg-red-50 border border-red-200 text-red-700 text-sm p-3">
          {error}
        </div>
      )}

      {/*
        Le tableau à sept colonnes mesurait 1 211 px : sur un écran de 1 280 px
        la colonne « Action » sortait de l'écran, donc le lien vers la fiche
        client était inaccessible. On ne garde au tableau que cinq colonnes
        (date et échéance réunies, secteur et ville réunies) à partir de
        1 024 px, et une liste de cartes en dessous.
      */}
      <div className="hidden overflow-x-auto rounded-xl bg-white shadow-sm lg:block">
        <table className="w-full align-top">
          <thead className="bg-slate-100">
            <tr>
              <th className="px-4 py-3 text-left">Date</th>
              <th className="px-4 py-3 text-left">Organisation</th>
              <th className="px-4 py-3 text-left">Type</th>
              <th className="px-4 py-3 text-left">Secteur</th>
              <th className="px-4 py-3 text-left">Action</th>
            </tr>
          </thead>

          <tbody>
            {loading && (
              <tr>
                <td colSpan={5} className="p-6 text-slate-500">
                  <div className="flex items-center gap-3">
                    <Spinner size="sm" decorative />
                    Chargement…
                  </div>
                </td>
              </tr>
            )}

            {!loading && filteredPublications.length === 0 && (
              <tr>
                <td colSpan={5} className="p-6 text-slate-500">
                  Aucune publication ne correspond à ces critères.
                </td>
              </tr>
            )}

            {filteredPublications.map((pub) => (
              <tr key={pub.id} className="border-t align-top">
                <td className="whitespace-nowrap px-4 py-3 text-slate-600">
                  {pub.date_publication || "—"}
                  {pub.type_publication === "appel_offre" && (
                    <span className="mt-1 block text-xs text-slate-500">
                      échéance {pub.echeance || "inconnue"}
                    </span>
                  )}
                </td>

                <td className="px-4 py-3">
                  <p className="font-medium">{pub.nom_entreprise}</p>
                  {pub.titre && (
                    <p
                      className="mt-1 max-w-xl text-sm font-normal leading-snug text-slate-500"
                      title={pub.titre}
                    >
                      {pub.titre}
                    </p>
                  )}
                </td>

                <td className="px-4 py-3">
                  <span
                    className={`inline-block whitespace-nowrap rounded-full px-3 py-1 text-sm ${
                      pub.type_publication === "appel_offre"
                        ? "bg-orange-100 text-orange-700"
                        : "bg-blue-100 text-blue-700"
                    }`}
                  >
                    {formatPublicationType(pub.type_publication)}
                  </span>

                  {pub.type_publication === "appel_offre" && pub.statut && (
                    <span
                      className={`mt-1 inline-block whitespace-nowrap rounded-full px-2 py-0.5 text-xs ${
                        STATUT_CLASS[pub.statut] ?? "bg-slate-100 text-slate-600"
                      }`}
                    >
                      {STATUT_LABEL[pub.statut] ?? pub.statut}
                    </span>
                  )}
                </td>

                <td className="px-4 py-3 text-slate-600">
                  {pub.secteur || "—"}
                  {pub.ville && (
                    <span className="mt-1 block text-xs text-slate-400">
                      {pub.ville}
                    </span>
                  )}
                </td>

                <td className="px-4 py-3">
                  <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
                    <Link
                      to={`/clients/${encodeURIComponent(pub.nom_entreprise)}`}
                      className="whitespace-nowrap rounded-lg bg-slate-900 px-3 py-1 text-white transition hover:bg-slate-700"
                    >
                      Client
                    </Link>

                    {pub.source_url && (
                      <a
                        href={pub.source_url}
                        target="_blank"
                        rel="noreferrer"
                        className="inline-flex items-center gap-1 whitespace-nowrap text-sm text-blue-600 hover:underline"
                      >
                        Annonce <ExternalLink size={14} />
                      </a>
                    )}
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <ul className="divide-y divide-slate-100 overflow-hidden rounded-xl bg-white shadow-sm lg:hidden">
        {loading && <li className="flex items-center gap-3 p-6 text-slate-500"><Spinner size="sm" decorative />Chargement…</li>}

        {!loading && filteredPublications.length === 0 && (
          <li className="p-6 text-slate-500">
            Aucune publication ne correspond à ces critères.
          </li>
        )}

        {filteredPublications.map((pub) => (
          <li key={pub.id} className="p-4">
            <div className="flex items-start justify-between gap-3">
              <div className="min-w-0">
                <p className="font-medium text-slate-900">
                  {pub.nom_entreprise}
                </p>

                {pub.titre && (
                  <p className="mt-0.5 text-sm leading-snug text-slate-500">
                    {pub.titre}
                  </p>
                )}
              </div>

              <span
                className={`shrink-0 rounded-full px-2 py-0.5 text-xs ${
                  pub.type_publication === "appel_offre"
                    ? "bg-orange-100 text-orange-700"
                    : "bg-blue-100 text-blue-700"
                }`}
              >
                {formatPublicationType(pub.type_publication)}
              </span>
            </div>

            <div className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-slate-500">
              <span>{pub.date_publication || "date inconnue"}</span>

              {pub.secteur && <span>· {pub.secteur}</span>}

              {pub.ville && <span>· {pub.ville}</span>}

              {pub.type_publication === "appel_offre" && (
                <span>· échéance {pub.echeance || "inconnue"}</span>
              )}

              {pub.type_publication === "appel_offre" && pub.statut && (
                <span
                  className={`rounded-full px-2 py-0.5 ${
                    STATUT_CLASS[pub.statut] ?? "bg-slate-100 text-slate-600"
                  }`}
                >
                  {STATUT_LABEL[pub.statut] ?? pub.statut}
                </span>
              )}
            </div>

            <div className="mt-3 flex items-center gap-3">
              <Link
                to={`/clients/${encodeURIComponent(pub.nom_entreprise)}`}
                className="rounded-lg bg-slate-900 px-3 py-1.5 text-sm text-white transition hover:bg-slate-700"
              >
                Fiche client
              </Link>

              {pub.source_url && (
                <a
                  href={pub.source_url}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex items-center gap-1 text-sm text-blue-600 hover:underline"
                >
                  Annonce <ExternalLink size={14} />
                </a>
              )}
            </div>
          </li>
        ))}
      </ul>
    </MainLayout>
  );
}
