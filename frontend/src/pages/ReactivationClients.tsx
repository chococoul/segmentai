import { useEffect, useMemo, useState } from "react";
import axios from "axios";
import MainLayout from "../layouts/MainLayout";
import DataTable from "react-data-table-component";
import { Link } from "react-router-dom";
import { apiUrl } from "../lib/api";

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

export default function ReactivationClients() {
  const [clients, setClients] = useState<ReactivationClient[]>([]);
  const [search, setSearch] = useState("");
  const [priorityFilter, setPriorityFilter] = useState("ALL");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    axios
      .get(apiUrl("/api/client-reactivation-realtime"))
      .then((res) => setClients(res.data))
      .finally(() => setLoading(false));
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
          className={
            row.priorite === "Critique"
              ? "bg-red-100 text-red-700 px-3 py-1 rounded-full"
              : row.priorite === "Haute"
                ? "bg-orange-100 text-orange-700 px-3 py-1 rounded-full"
                : row.priorite === "Normale"
                  ? "bg-blue-100 text-blue-700 px-3 py-1 rounded-full"
                  : "bg-green-100 text-green-700 px-3 py-1 rounded-full"
          }
        >
          {row.priorite}
        </span>
      ),
    },
    {
      name: "Score",
      selector: (row: ReactivationClient) => row.score_reactivation,
      center: true,
      width: "110px",
      sortable: true,
      cell: (row: ReactivationClient) => (
        <span
          className={
            row.score_reactivation >= 120
              ? "bg-red-100 text-red-700 font-bold px-3 py-1 rounded-lg"
              : row.score_reactivation >= 90
                ? "bg-orange-100 text-orange-700 font-bold px-3 py-1 rounded-lg"
                : row.score_reactivation >= 60
                  ? "bg-blue-100 text-blue-700 font-bold px-3 py-1 rounded-lg"
                  : "bg-green-100 text-green-700 font-bold px-3 py-1 rounded-lg"
          }
        >
          {row.score_reactivation}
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
          className={`rounded-2xl bg-slate-50 p-4 text-left transition hover:shadow-md focus:outline-none focus-visible:ring-2 focus-visible:ring-slate-400 ${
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

      <div className="bg-white rounded-2xl p-4 sm:p-6 shadow-sm">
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
      </div>
    </MainLayout>
  );
}
