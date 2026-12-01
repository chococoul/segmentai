import { useEffect, useMemo, useState } from "react";
import axios from "axios";
import MainLayout from "../layouts/MainLayout";
import DataTable from "react-data-table-component";
import { Link } from "react-router-dom";
import { apiUrl } from "../lib/api";
import { useCompactLayout } from "../lib/useCompactLayout";
import { CHURN_SEUILS } from "../lib/seuils";

interface ReactivationClient {
  organisation: string;
  total_jobs: number;
  total_tenders: number;
  total_interactions: number;
  premiere_activite: string;
  derniere_activite: string;
  jours_inactivite: number;
  priorite: string;
  action: string;
  score_reactivation: number;
}

const PRIORITIES = [
  {
    key: "Critique",
    label: "Critiques",
    card: "bg-red-50",
    text: "text-red-600",
    ring: "ring-red-400",
  },
  {
    key: "Haute",
    label: "Hautes",
    card: "bg-orange-50",
    text: "text-orange-600",
    ring: "ring-orange-400",
  },
  {
    key: "Normale",
    label: "Normales",
    card: "bg-blue-50",
    text: "text-blue-600",
    ring: "ring-blue-400",
  },
  {
    key: "Faible",
    label: "Faibles",
    card: "bg-green-50",
    text: "text-green-600",
    ring: "ring-green-400",
  },
] as const;

const PRIORITY_ORDER: Record<string, number> = {
  Critique: 4,
  Haute: 3,
  Normale: 2,
  Faible: 1,
};

function priorityClass(priorite: string): string {
  if (priorite === "Critique") return "bg-red-100 text-red-700";
  if (priorite === "Haute") return "bg-orange-100 text-orange-700";
  if (priorite === "Normale") return "bg-blue-100 text-blue-700";
  return "bg-green-100 text-green-700";
}

function scoreClass(score: number): string {
  if (score >= CHURN_SEUILS.critique) return "bg-red-100 text-red-700";
  if (score >= CHURN_SEUILS.haute) return "bg-orange-100 text-orange-700";
  if (score >= CHURN_SEUILS.normale) return "bg-blue-100 text-blue-700";
  return "bg-green-100 text-green-700";
}

export default function ReactivationClients() {
  const [clients, setClients] = useState<ReactivationClient[]>([]);
  const [search, setSearch] = useState("");
  const [priorityFilter, setPriorityFilter] = useState("ALL");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const compact = useCompactLayout();

  const loadData = async () => {
    setLoading(true);
    setError(null);

    try {
      const res = await axios.get<ReactivationClient[]>(
        apiUrl("/api/client-reactivation-realtime"),
      );
      setClients(res.data);
    } catch {
      setError(
        "Impossible de charger la liste de réactivation. Réessayez dans un instant.",
      );
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const counts = useMemo(() => {
    return Object.fromEntries(
      PRIORITIES.map(({ key }) => [
        key,
        clients.filter((client) => client.priorite === key).length,
      ]),
    ) as Record<string, number>;
  }, [clients]);

  const columns = [
    {
      name: "Organisation",
      cell: (row: ReactivationClient) => (
        <Link
          to={`/clients/${encodeURIComponent(row.organisation)}`}
          className="text-blue-600 hover:underline font-medium"
        >
          {row.organisation}
        </Link>
      ),
      grow: 3,
      wrap: true,
    },
    {
      name: "Offres d'emploi",
      selector: (row: ReactivationClient) => row.total_jobs,
      sortable: true,
      center: true,
    },
    {
      name: "Appels d'offres",
      selector: (row: ReactivationClient) => row.total_tenders,
      sortable: true,
      center: true,
    },
    {
      name: "Interactions",
      selector: (row: ReactivationClient) => row.total_interactions,
      sortable: true,
      center: true,
    },
    {
      name: "Inactivité",
      selector: (row: ReactivationClient) => row.jours_inactivite,
      sortable: true,
      center: true,
    },
    {
      name: "Priorité",
      sortable: true,
      center: true,
      grow: 2,
      cell: (row: ReactivationClient) => (
        <span
          className={`${priorityClass(row.priorite)} px-3 py-1 rounded-full`}
        >
          {row.priorite}
        </span>
      ),
    },
    {
      name: "Churn",
      selector: (row: ReactivationClient) => row.score_reactivation,
      center: true,
      width: "110px",
      sortable: true,
      cell: (row: ReactivationClient) => (
        <span
          className={`${scoreClass(row.score_reactivation)} font-bold px-3 py-1 rounded-lg`}
        >
          {row.score_reactivation}
          <span className="font-normal text-slate-400">/100</span>
        </span>
      ),
    },
    {
      name: "Action",
      grow: 2,
      wrap: true,
      selector: (row: ReactivationClient) => row.action,
    },
  ];

  const sortedClients = useMemo(() => {
    return clients
      .filter((client) =>
        client.organisation.toLowerCase().includes(search.toLowerCase()),
      )
      .filter((client) =>
        priorityFilter === "ALL" ? true : client.priorite === priorityFilter,
      )
      .sort((a, b) => {
        const priorityDiff =
          (PRIORITY_ORDER[b.priorite] ?? 0) - (PRIORITY_ORDER[a.priorite] ?? 0);

        if (priorityDiff !== 0) {
          return priorityDiff;
        }

        return b.score_reactivation - a.score_reactivation;
      });
  }, [clients, search, priorityFilter]);

  return (
    <MainLayout>
      {error && (
        <div
          role="alert"
          className="mb-6 flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-red-300 bg-red-50 px-5 py-4 text-red-800"
        >
          <p className="text-sm">{error}</p>
          <button
            type="button"
            onClick={loadData}
            className="rounded-lg bg-red-600 px-3 py-1.5 text-sm font-medium text-white hover:bg-red-700"
          >
            Réessayer
          </button>
        </div>
      )}

      <header className="mb-6">
        <h1 className="text-3xl sm:text-4xl font-bold text-slate-900">
          Réactivation clients
        </h1>

        <p className="mt-2 max-w-3xl text-slate-500">
          Organisations silencieuses depuis 91 à 365 jours. Au-delà d'un an sans
          publication, le compte est considéré comme fermé et ne figure plus
          ici.
        </p>
      </header>

      <div
        className="grid grid-cols-2 gap-3 mb-6 md:grid-cols-3 xl:grid-cols-5"
        role="group"
        aria-label="Filtrer par priorité"
      >
        {PRIORITIES.map(({ key, label, card, text, ring }) => (
          <button
            key={key}
            type="button"
            onClick={() => setPriorityFilter(priorityFilter === key ? "ALL" : key)}
            aria-pressed={priorityFilter === key}
            className={`${card} rounded-2xl p-4 text-left transition hover:shadow-md focus:outline-none focus-visible:ring-2 ${ring} ${
              priorityFilter === key ? "shadow-md ring-2" : ""
            }`}
          >
            <p className="text-sm text-gray-500">{label}</p>
            <p className={`text-3xl font-bold tabular-nums ${text}`}>
              {counts[key] ?? 0}
            </p>
          </button>
        ))}

        <button
          type="button"
          onClick={() => setPriorityFilter("ALL")}
          aria-pressed={priorityFilter === "ALL"}
          className={`col-span-2 rounded-2xl bg-slate-50 p-4 text-left transition hover:shadow-md focus:outline-none focus-visible:ring-2 focus-visible:ring-slate-400 md:col-span-1 ${
            priorityFilter === "ALL" ? "shadow-md ring-2 ring-slate-400" : ""
          }`}
        >
          <p className="text-sm text-gray-500">Tous</p>
          <p className="text-3xl font-bold tabular-nums text-slate-700">
            {clients.length}
          </p>
        </button>
      </div>

      <div className="mb-4 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <input
          type="search"
          placeholder="Rechercher une organisation…"
          aria-label="Rechercher une organisation"
          className="w-full rounded-xl border border-slate-200 bg-white px-4 py-2 sm:max-w-md"
          value={search}
          onChange={(event) => setSearch(event.target.value)}
        />

        <p className="text-sm text-slate-500">
          {sortedClients.length} compte{sortedClients.length > 1 ? "s" : ""}
          {priorityFilter !== "ALL" ? ` · priorité ${priorityFilter}` : ""}
        </p>
      </div>

      <div className="rounded-2xl bg-white p-4 shadow-sm sm:p-6">
        {compact ? (
          <>
            {loading && <p className="text-sm text-slate-500">Chargement…</p>}

            {!loading && sortedClients.length === 0 && (
              <p className="text-sm text-slate-500">
                Aucun compte ne correspond à cette recherche.
              </p>
            )}

            <ul className="divide-y divide-slate-100">
              {sortedClients.map((client) => (
                <li key={client.organisation} className="py-3 first:pt-0 last:pb-0">
                  <div className="flex items-start justify-between gap-3">
                    <Link
                      to={`/clients/${encodeURIComponent(client.organisation)}`}
                      className="min-w-0 font-medium text-blue-600 hover:underline"
                    >
                      {client.organisation}
                    </Link>

                    <span
                      className={`shrink-0 rounded-full px-2 py-0.5 text-xs ${priorityClass(
                        client.priorite,
                      )}`}
                    >
                      {client.priorite}
                    </span>
                  </div>

                  <div className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 text-sm text-slate-600">
                    <span>
                      <b className="tabular-nums">{client.total_jobs}</b> offres
                    </span>
                    <span>
                      <b className="tabular-nums">{client.total_tenders}</b>{" "}
                      appels
                    </span>
                    <span>
                      <b className="tabular-nums">{client.total_interactions}</b>{" "}
                      interactions
                    </span>
                    <span>
                      <b className="tabular-nums">{client.jours_inactivite}</b> j
                      de silence
                    </span>
                    <span
                      className={`rounded-lg px-2 py-0.5 text-xs font-bold ${scoreClass(
                        client.score_reactivation,
                      )}`}
                    >
                      score {client.score_reactivation}
                    </span>
                  </div>

                  <p className="mt-2 text-sm text-slate-500">{client.action}</p>
                </li>
              ))}
            </ul>
          </>
        ) : (
          <DataTable
            columns={columns}
            data={sortedClients}
            progressPending={loading}
            pagination
            paginationPerPage={25}
            paginationRowsPerPageOptions={[25, 50, 100]}
            highlightOnHover
            striped
            responsive
          />
        )}
      </div>
    </MainLayout>
  );
}
