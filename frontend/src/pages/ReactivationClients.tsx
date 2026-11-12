import { useEffect, useState } from "react";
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

  derniere_activite: string;

  jours_inactivite: number;

  priorite: string;

  action: string;

  score_reactivation: number;
}

export default function ReactivationClients() {
  const [clients, setClients] = useState<ReactivationClient[]>([]);
  const [search, setSearch] = useState("");
  const [priorityFilter, setPriorityFilter] = useState("ALL");

  useEffect(() => {
    axios
      .get(apiUrl("/api/client-reactivation"))
      .then((res) => setClients(res.data));
  }, []);

  const columns = [
    {
      name: "Organisation",

      cell: (row: ReactivationClient) => (
        <Link
          to={`/clients/${encodeURIComponent(row.organisation)}`}
          className="
        text-blue-600
        hover:underline
        font-medium
      "
        >
          {row.organisation}
        </Link>
      ),

      grow: 3,
      wrap: true,
    },

    {
      name: "Jobs",
      selector: (row: ReactivationClient) => row.total_jobs,
      sortable: true,
      center: true,
    },

    {
      name: "AO",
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
      width: "120px",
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

  const filteredClients = clients
    .filter((client) =>
      client.organisation.toLowerCase().includes(search.toLowerCase()),
    )
    .filter((client) =>
      priorityFilter === "ALL" ? true : client.priorite === priorityFilter,
    );

  const sortedClients = [...filteredClients].sort((a, b) => {
    const priorityOrder: Record<string, number> = {
      Critique: 4,
      Haute: 3,
      Normale: 2,
      Faible: 1,
    };

    const priorityDiff = priorityOrder[b.priorite] - priorityOrder[a.priorite];

    if (priorityDiff !== 0) {
      return priorityDiff;
    }

    return b.score_reactivation - a.score_reactivation;
  });
  return (
    <MainLayout>
      <h1 className="text-4xl font-bold mb-2">Réactivation Clients</h1>

      <p className="text-gray-500 mb-8">
        Organisations historiques à fort potentiel de reconquête.
      </p>

      <div className="grid grid-cols-4 gap-4 mb-6">
        <div
          onClick={() => setPriorityFilter("Critique")}
          className="
                bg-red-50
                rounded-2xl
                p-4
                cursor-pointer
                hover:shadow-md
                transition
            "
        >
          <p className="text-sm text-gray-500">Critiques</p>

          <p className="text-3xl font-bold text-red-600">
            {clients.filter((c) => c.priorite === "Critique").length}
          </p>
        </div>

        <div
          className="bg-orange-50 rounded-2xl rounded-2xl
                p-4
                cursor-pointer
                hover:shadow-md
                transition"
          onClick={() => setPriorityFilter("Haute")}
        >
          <p className="text-sm text-gray-500">Hautes</p>
          <p className="text-3xl font-bold text-orange-600">
            {clients.filter((c) => c.priorite === "Haute").length}
          </p>
        </div>

        <div
          className="bg-blue-50 rounded-2xl rounded-2xl
                p-4
                cursor-pointer
                hover:shadow-md
                transition"
          onClick={() => setPriorityFilter("Normale")}
        >
          <p className="text-sm text-gray-500">Normales</p>
          <p className="text-3xl font-bold text-blue-600">
            {clients.filter((c) => c.priorite === "Normale").length}
          </p>
        </div>

        <div
          className="bg-green-50 rounded-2xl rounded-2xl
                p-4
                cursor-pointer
                hover:shadow-md
                transition"
          onClick={() => setPriorityFilter("Faible")}
        >
          <p className="text-sm text-gray-500">Faibles</p>
          <p className="text-3xl font-bold text-green-600">
            {clients.filter((c) => c.priorite === "Faible").length}
          </p>
        </div>
        <div
          onClick={() => setPriorityFilter("ALL")}
          className="
                bg-slate-50
                rounded-2xl
                p-4
                cursor-pointer
                "
        >
          <p className="text-sm text-gray-500">Clients Dormants</p>

          <p className="text-3xl font-bold text-slate-700">{clients.length}</p>
        </div>
      </div>
      <input
        type="text"
        placeholder="Rechercher une organisation..."
        className="border rounded-xl px-4 py-2 w-full max-w-md mb-4"
        value={search}
        onChange={(e) => setSearch(e.target.value)}
      />

      <div className="bg-white rounded-2xl p-6 shadow-sm">
        <DataTable
          columns={columns}
          data={sortedClients}
          pagination
          paginationPerPage={100}
          paginationRowsPerPageOptions={[25, 50, 100, 300]}
          highlightOnHover
          striped
          responsive
        />
      </div>
    </MainLayout>
  );
}
