import MainLayout from "../layouts/MainLayout";
import Spinner from "../components/ui/Spinner";
import { Search } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import axios from "axios";
import { Link } from "react-router-dom";
import { apiUrl } from "../lib/api";
import Avatar from "../components/ui/Avatar";
import Badge from "../components/ui/Badge";
import { formatCompactFcfa } from "../components/risk/formatters";
import { churnColor } from "../lib/seuils";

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

/**
 * Vue « valeur » du même compte, issue du moteur de scoring (`/api/client-scores`).
 * On la joint à la vue « volume » (`/api/organisations`) pour que la liste des
 * comptes n'affiche pas moins d'informations que la fiche client.
 */
interface ClientScoreLite {
  organisation: string;
  total_interactions: number;
  jours_depuis_pub: number;
  rfm_score: number;
  predicted_churn: number;
  segment: string;
  priority: string;
  action: string;
  ca_estime_split: number;
  est_dormant: boolean;
  est_perdu: boolean;
  est_ferme: boolean;
}

interface OrganisationRow extends Organisation {
  score?: ClientScoreLite;
}

const cleOrganisation = (nom: string) => nom.trim().toLowerCase();

/** Suffixes juridiques ignorés pour rapprocher deux orthographes d'un compte. */
const SUFFIXES_JURIDIQUES = new Set([
  "sa",
  "sarl",
  "sas",
  "suarl",
  "ltd",
  "limited",
  "cie",
  "et",
]);

function motsCles(nom: string): string[] {
  return nom
    .toLowerCase()
    .replace(/[^a-z0-9à-ÿ\s]/g, " ")
    .split(/\s+/)
    .filter((mot) => mot.length > 2 && !SUFFIXES_JURIDIQUES.has(mot));
}

/** Les segments de volume reprennent les tons statut de DashLite. */
const SEGMENT_TONE: Record<string, "success" | "info" | "neutral"> = {
  Fréquent: "success",
  Régulier: "info",
  Occasionnel: "neutral",
};

const PRIORITE_TONE: Record<string, "danger" | "warning" | "info" | "neutral"> = {
  Critique: "danger",
  Haute: "warning",
  Normale: "info",
  Faible: "neutral",
};

function SegmentBadge({ segment }: { segment: string }) {
  return (
    <Badge tone={SEGMENT_TONE[segment] ?? "neutral"} dot>
      {segment}
    </Badge>
  );
}

export default function Customers() {
  const [organisations, setOrganisations] = useState<Organisation[]>([]);
  const [scores, setScores] = useState<ClientScoreLite[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [search, setSearch] = useState("");

  useEffect(() => {
    Promise.allSettled([
      axios.get<Organisation[]>(apiUrl("/api/organisations")),
      axios.get<ClientScoreLite[]>(apiUrl("/api/client-scores")),
    ])
      .then(([orgRes, scoreRes]) => {
        if (orgRes.status === "fulfilled") {
          setOrganisations(orgRes.value.data);
          setError(null);
        } else {
          setError("Impossible de charger les organisations.");
        }

        if (scoreRes.status === "fulfilled") {
          setScores(scoreRes.value.data);
        }
      })
      .finally(() => setLoading(false));
  }, []);

  const lignes = useMemo<OrganisationRow[]>(() => {
    const index = new Map<string, ClientScoreLite>();
    for (const score of scores) {
      index.set(cleOrganisation(score.organisation), score);
    }

    return organisations.map((org) => {
      const direct = index.get(cleOrganisation(org.nom_entreprise));
      if (direct) {
        return { ...org, score: direct };
      }

      // Repli tolérant : « Fekola SA » et « Mine Fekola » désignent le même
      // compte. On ne retient le rapprochement que s'il est unique.
      const wanted = motsCles(org.nom_entreprise);
      const candidats = wanted.length
        ? scores.filter((score) => {
            const have = motsCles(score.organisation);
            return wanted.some((mot) => have.includes(mot));
          })
        : [];

      return {
        ...org,
        score: candidats.length === 1 ? candidats[0] : undefined,
      };
    });
  }, [organisations, scores]);

  const counts = useMemo(() => {
    const offres = organisations.reduce(
      (total, org) => total + org.offres_emploi,
      0,
    );
    const appels = organisations.reduce(
      (total, org) => total + org.appels_offre,
      0,
    );
    const caEstime = lignes.reduce(
      (total, row) => total + (row.score?.ca_estime_split ?? 0),
      0,
    );
    return {
      offres,
      appels,
      caEstime,
      sansOffre: organisations.filter((org) => org.offres_emploi === 0).length,
    };
  }, [organisations, lignes]);

  const searchTerm = search.trim().toLowerCase();

  const filteredOrganisations = lignes.filter((org) =>
    org.nom_entreprise.toLowerCase().includes(searchTerm),
  );

  return (
    <MainLayout>
      <h1 className="mb-2 text-3xl font-bold sm:text-4xl">Organisations</h1>

      <p className="text-slate-500 mb-6">
        Organisations publiant sur Malibaara, offres d'emploi et appels
        d'offres confondus.
      </p>

      <div className="grid grid-cols-2 md:grid-cols-5 gap-4 mb-6">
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
            CA estimé
          </p>
          <p className="text-3xl font-bold mt-2 tabular-nums">
            {formatCompactFcfa(counts.caEstime)}
          </p>
          <p className="text-xs text-slate-500 mt-1">scoring temps réel</p>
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
              <th className="p-4 text-right">RFM</th>
              <th className="p-4 text-right">CA estimé</th>
              <th className="p-4 text-left">Priorité</th>
              <th className="p-4 text-left"></th>
            </tr>
          </thead>

          <tbody>
            {loading && (
              <tr>
                <td colSpan={9} className="p-6 text-slate-500">
                  <div className="flex items-center gap-3">
                    <Spinner size="sm" decorative />
                    Chargement…
                  </div>
                </td>
              </tr>
            )}

            {!loading && filteredOrganisations.length === 0 && (
              <tr>
                <td colSpan={9} className="p-6 text-slate-500">
                  Aucune organisation ne correspond à cette recherche.
                </td>
              </tr>
            )}

            {filteredOrganisations.map((org) => (
              <tr key={org.nom_entreprise} className="border-t">
                <td className="p-4">
                  <div className="flex items-center gap-3">
                    <Avatar name={org.nom_entreprise} size="md" />
                    <span className="font-medium">{org.nom_entreprise}</span>
                  </div>
                </td>

                <td className="p-4 text-right tabular-nums">
                  {org.offres_emploi}
                </td>

                <td className="p-4 text-right tabular-nums">
                  <span className="inline-flex items-center gap-2">
                    {org.appels_offre}
                    {org.appels_ouverts > 0 && (
                      <Badge tone="success">
                        {org.appels_ouverts} ouvert
                        {org.appels_ouverts > 1 ? "s" : ""}
                      </Badge>
                    )}
                  </span>
                </td>

                <td className="p-4 text-right font-semibold tabular-nums">
                  {org.publications}
                </td>

                <td className="p-4">
                  <SegmentBadge segment={org.segment_volume} />
                </td>

                <td className="p-4 text-right tabular-nums">
                  {org.score ? (
                    <>
                      <span>{org.score.rfm_score}/15</span>
                      <span
                        className={`block text-xs font-semibold ${churnColor(org.score.predicted_churn)}`}
                      >
                        {org.score.predicted_churn}% churn
                      </span>
                    </>
                  ) : (
                    <span className="text-slate-400">—</span>
                  )}
                </td>

                <td className="p-4 text-right tabular-nums">
                  {org.score ? (
                    formatCompactFcfa(org.score.ca_estime_split)
                  ) : (
                    <span className="text-slate-400">—</span>
                  )}
                </td>

                <td className="p-4">
                  {org.score ? (
                    <Badge tone={PRIORITE_TONE[org.score.priority] ?? "neutral"} dot>
                      {org.score.priority}
                    </Badge>
                  ) : (
                    <span className="text-slate-400">—</span>
                  )}
                </td>

                <td className="p-4">
                  <Link
                    to={`/clients/${encodeURIComponent(org.nom_entreprise)}`}
                    className="bg-accent hover:bg-accent-dark text-white px-3 py-1 rounded-lg transition whitespace-nowrap"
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
        {loading && <li className="flex items-center gap-3 p-6 text-slate-500"><Spinner size="sm" decorative />Chargement…</li>}

        {!loading && filteredOrganisations.length === 0 && (
          <li className="p-6 text-slate-500">
            Aucune organisation ne correspond à cette recherche.
          </li>
        )}

        {filteredOrganisations.map((org) => (
          <li key={org.nom_entreprise} className="p-4">
            <div className="flex items-start justify-between gap-3">
              <div className="flex min-w-0 items-center gap-3">
                <Avatar name={org.nom_entreprise} size="sm" />
                <p className="min-w-0 font-medium text-slate-900">
                  {org.nom_entreprise}
                </p>
              </div>

              <SegmentBadge segment={org.segment_volume} />
            </div>

            <div className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 text-sm text-slate-600">
              <span>
                <b className="tabular-nums">{org.offres_emploi}</b> offres
              </span>

              <span>
                <b className="tabular-nums">{org.appels_offre}</b> appels
                {org.appels_ouverts > 0 && (
                  <Badge tone="success">
                    {org.appels_ouverts} ouvert
                    {org.appels_ouverts > 1 ? "s" : ""}
                  </Badge>
                )}
              </span>

              <span>
                <b className="tabular-nums">{org.publications}</b> au total
              </span>
            </div>

            {org.score && (
              <div className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-slate-500">
                <span>
                  RFM <b>{org.score.rfm_score}/15</b>
                </span>
                <span>
                  CA <b>{formatCompactFcfa(org.score.ca_estime_split)}</b>
                </span>
                <span className={churnColor(org.score.predicted_churn)}>
                  Churn {org.score.predicted_churn}%
                </span>
                <Badge
                  tone={PRIORITE_TONE[org.score.priority] ?? "neutral"}
                  dot
                >
                  {org.score.priority}
                </Badge>
              </div>
            )}

            <Link
              to={`/clients/${encodeURIComponent(org.nom_entreprise)}`}
              className="mt-3 inline-block rounded-lg bg-accent px-3 py-1.5 text-sm text-white transition hover:bg-accent-dark"
            >
              Voir la fiche
            </Link>
          </li>
        ))}
      </ul>
    </MainLayout>
  );
}
