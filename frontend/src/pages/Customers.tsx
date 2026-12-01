import MainLayout from "../layouts/MainLayout";
import { Search } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import axios from "axios";
import { Link } from "react-router-dom";
import { apiUrl } from "../lib/api";

interface Organisation {
  nom_entreprise: string;
  offres_emploi: number;
  appels_offre: number;
  appels_ouverts: number;
  /** Total offres + appels. C'est la base du segment de volume. */
  publications: number;
  /** Segment de VOLUME (Fréquent/Régulier/Occasionnel), distinct du segment de valeur RFM. */
  segment_volume: string;
}

function SegmentBadge({ segment }: { segment: string }) {
  const className =
    segment === "Fréquent"
      ? "bg-yellow-100 text-yellow-700"
      : segment === "Régulier"
        ? "bg-blue-100 text-blue-700"
        : "bg-orange-100 text-orange-700";

  return (
    <span className={`px-3 py-1 rounded-full text-sm ${className}`}>
      {segment}
    </span>
  );
}

export default function Customers() {
  const [organisations, setOrganisations] = useState<Organisation[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [search, setSearch] = useState("");

  useEffect(() => {
    axios
      .get<Organisation[]>(apiUrl("/api/organisations"))
      .then((response) => {
        setOrganisations(response.data);
        setError(null);
      })
      .catch(() => setError("Impossible de charger les organisations."))
      .finally(() => setLoading(false));
  }, []);

  const counts = useMemo(() => {
    const offres = organisations.reduce(
      (total, org) => total + org.offres_emploi,
      0,
    );
    const appels = organisations.reduce(
      (total, org) => total + org.appels_offre,
      0,
    );
    return {
      offres,
      appels,
      sansOffre: organisations.filter((org) => org.offres_emploi === 0).length,
    };
  }, [organisations]);

  const searchTerm = search.trim().toLowerCase();

  const filteredOrganisations = organisations.filter((org) =>
    org.nom_entreprise.toLowerCase().includes(searchTerm),
  );

  return (
    <MainLayout>
      <h1 className="mb-2 text-3xl font-bold sm:text-4xl">Organisations</h1>

      <p className="text-slate-500 mb-6">
        Organisations publiant sur Malibaara, offres d'emploi et appels
        d'offres confondus.
      </p>

      <div className="grid grid-cols-2 md:grid-cols-4 gap-4 mb-6">
        <div className="bg-white rounded-xl p-4 shadow-sm">
          <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">
            Organisations
          </p>
          <p className="text-3xl font-bold mt-2 tabular-nums">
            {organisations.length}
          </p>
        </div>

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
            Sans offre d'emploi
          </p>
          <p className="text-3xl font-bold mt-2 tabular-nums text-orange-600">
            {counts.sansOffre}
          </p>
          <p className="text-xs text-slate-500 mt-1">
            publiant uniquement des appels d'offres
          </p>
        </div>
      </div>

      <div className="bg-white p-4 rounded-xl shadow-sm mb-4 flex items-center gap-3">
        <Search size={18} />
        <input
          type="text"
          value={search}
          placeholder="Rechercher une organisation..."
          className="w-full outline-none"
          onChange={(event) => setSearch(event.target.value)}
        />
      </div>

      <div className="mb-4 flex flex-wrap gap-4 text-sm text-slate-500">
        <span>{filteredOrganisations.length} organisations affichées</span>
        <span>
          {counts.offres} offres d'emploi · {counts.appels} appels d'offres
        </span>
      </div>

      {error && (
        <div className="mb-4 rounded-lg bg-red-50 border border-red-200 text-red-700 text-sm p-3">
          {error}
        </div>
      )}

      <div className="hidden overflow-x-auto rounded-xl bg-white shadow-sm md:block">
        <table className="w-full">
          <thead className="bg-slate-100">
            <tr>
              <th className="p-4 text-left">Organisation</th>
              <th className="p-4 text-right">Offres d'emploi</th>
              <th className="p-4 text-right">Appels d'offres</th>
              <th className="p-4 text-right">Total</th>
              <th className="p-4 text-left">Segment</th>
              <th className="p-4 text-left"></th>
            </tr>
          </thead>

          <tbody>
            {loading && (
              <tr>
                <td colSpan={6} className="p-6 text-slate-500">
                  Chargement…
                </td>
              </tr>
            )}

            {!loading && filteredOrganisations.length === 0 && (
              <tr>
                <td colSpan={6} className="p-6 text-slate-500">
                  Aucune organisation ne correspond à cette recherche.
                </td>
              </tr>
            )}

            {filteredOrganisations.map((org) => (
              <tr key={org.nom_entreprise} className="border-t">
                <td className="p-4 font-medium">{org.nom_entreprise}</td>

                <td className="p-4 text-right tabular-nums">
                  {org.offres_emploi}
                </td>

                <td className="p-4 text-right tabular-nums">
                  <span className="inline-flex items-center gap-2">
                    {org.appels_offre}
                    {org.appels_ouverts > 0 && (
                      <span className="rounded-full bg-emerald-100 px-2 py-0.5 text-xs text-emerald-700">
                        {org.appels_ouverts} ouvert
                        {org.appels_ouverts > 1 ? "s" : ""}
                      </span>
                    )}
                  </span>
                </td>

                <td className="p-4 text-right font-semibold tabular-nums">
                  {org.publications}
                </td>

                <td className="p-4">
                  <SegmentBadge segment={org.segment_volume} />
                </td>

                <td className="p-4">
                  <Link
                    to={`/clients/${encodeURIComponent(org.nom_entreprise)}`}
                    className="bg-slate-900 hover:bg-slate-700 text-white px-3 py-1 rounded-lg transition whitespace-nowrap"
                  >
                    Voir
                  </Link>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {/* Même contenu en cartes sous 768 px : le tableau y est trop large. */}
      <ul className="divide-y divide-slate-100 overflow-hidden rounded-xl bg-white shadow-sm md:hidden">
        {loading && <li className="p-6 text-slate-500">Chargement…</li>}

        {!loading && filteredOrganisations.length === 0 && (
          <li className="p-6 text-slate-500">
            Aucune organisation ne correspond à cette recherche.
          </li>
        )}

        {filteredOrganisations.map((org) => (
          <li key={org.nom_entreprise} className="p-4">
            <div className="flex items-start justify-between gap-3">
              <p className="min-w-0 font-medium text-slate-900">
                {org.nom_entreprise}
              </p>

              <SegmentBadge segment={org.segment_volume} />
            </div>

            <div className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 text-sm text-slate-600">
              <span>
                <b className="tabular-nums">{org.offres_emploi}</b> offres
              </span>

              <span>
                <b className="tabular-nums">{org.appels_offre}</b> appels
                {org.appels_ouverts > 0 && (
                  <span className="ml-1 rounded-full bg-emerald-100 px-2 py-0.5 text-xs text-emerald-700">
                    {org.appels_ouverts} ouvert
                    {org.appels_ouverts > 1 ? "s" : ""}
                  </span>
                )}
              </span>

              <span>
                <b className="tabular-nums">{org.publications}</b> au total
              </span>
            </div>

            <Link
              to={`/clients/${encodeURIComponent(org.nom_entreprise)}`}
              className="mt-3 inline-block rounded-lg bg-slate-900 px-3 py-1.5 text-sm text-white transition hover:bg-slate-700"
            >
              Voir la fiche
            </Link>
          </li>
        ))}
      </ul>
    </MainLayout>
  );
}
