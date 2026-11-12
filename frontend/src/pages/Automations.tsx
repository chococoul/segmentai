import { useEffect, useState } from "react";
import MainLayout from "../layouts/MainLayout";
import DataTable from "react-data-table-component";
import axios from "axios";
import { apiUrl } from "../lib/api";

interface WorkflowItem {
  id: string;
  nom: string;
  statut: string;
  created_at: string;
  updated_at: string;
}

interface OpportunityItem {
  organisation: string;
  action: string;
  score_reactivation: number;
}

export default function Automations() {
  const [workflows, setWorkflows] = useState<WorkflowItem[]>([]);
  const [opportunities, setOpportunities] = useState<OpportunityItem[]>([]);

  useEffect(() => {
    axios
      .get(apiUrl("/api/automation-workflows"))
      .then((res) => setWorkflows(res.data));
    axios
      .get(apiUrl("/api/top-opportunities"))
      .then((res) => setOpportunities(res.data));
  }, []);

  const columns = [
    {
      name: "Workflow",
      selector: (row: WorkflowItem) => row.nom,
      sortable: true,
      grow: 2,
    },

    {
      name: "Statut",

      cell: (row: WorkflowItem) => (
        <span
          className={
            row.statut === "Actif"
              ? "bg-green-100 text-green-700 px-2 py-1 rounded"
              : "bg-red-100 text-red-700 px-2 py-1 rounded"
          }
        >
          {row.statut}
        </span>
      ),

      center: true,
    },

    {
      name: "Créé le",

      selector: (row: WorkflowItem) => row.created_at?.substring(0, 10),

      sortable: true,
    },

    {
      name: "Dernière mise à jour",

      selector: (row: WorkflowItem) => row.updated_at?.substring(0, 10),

      sortable: true,
    },

    {
      name: "ID",

      selector: (row: WorkflowItem) => row.id,

      grow: 2,
    },
    // {
    //   name: "Action",

    //   cell: (row: WorkflowItem) => (
    //     <a
    //       href={`http://localhost:5678/workflow/${row.id}`}
    //       target="_blank"
    //       rel="noreferrer"
    //       className="text-blue-600"
    //     >
    //       Voir
    //     </a>
    //   ),

    //   center: true,
    // },
  ];
  const activeWorkflows = workflows.filter((w) => w.statut === "Actif").length;
  return (
    <MainLayout>
      <h1 className="text-4xl font-bold mb-2">⚙️ Automatisations</h1>

      <p className="text-slate-500 mb-6">
        Gestion des workflows automatisés et intégration n8n.
      </p>

      <div className="grid grid-cols-1 md:grid-cols-4 gap-6 mb-8">
        <div className="bg-white p-6 rounded-2xl shadow-sm">
          <p className="text-slate-500 text-sm">Workflows Actifs</p>

          <p className="text-4xl font-bold mt-2">{workflows.length}</p>
        </div>

        <div className="bg-white p-6 rounded-2xl shadow-sm">
          <p className="text-slate-500 text-sm">Automatisations IA</p>

          <p className="text-4xl font-bold mt-2">{activeWorkflows}</p>
        </div>

        <div className="bg-white p-6 rounded-2xl shadow-sm">
          <p className="text-slate-500 text-sm">Exécutions Planifiées</p>

          <p className="text-4xl font-bold mt-2">Quotidien</p>
        </div>

        <div className="bg-white p-6 rounded-2xl shadow-sm">
          <p className="text-slate-500 text-sm">Taux de Succès</p>

          <p className="text-4xl font-bold mt-2 text-green-600">100%</p>
        </div>
      </div>

      <div className="bg-white rounded-2xl p-6 shadow-sm mb-8">
        <h2 className="text-xl font-semibold mb-4">🤖 Workflow du Jour</h2>

        <div className="bg-blue-50 border-l-4 border-blue-500 p-4 rounded-xl">
          <p className="font-medium">{workflows[0]?.nom}</p>

          <p className="text-slate-600 mt-2">
            Analyse 100 clients chaque matin à 08h00, sélectionne les 10
            meilleures opportunités de réactivation et génère automatiquement un
            rapport commercial.
          </p>
        </div>
      </div>

      <div className="bg-white rounded-2xl p-6 shadow-sm">
        <h2 className="text-xl font-semibold mb-6">📋 Workflows</h2>

        <DataTable
          columns={columns}
          data={workflows}
          pagination
          highlightOnHover
          striped
          responsive
          dense
        />
      </div>

      <div className="bg-white rounded-2xl p-6 shadow-sm mt-8">
        <h2 className="text-xl font-semibold mb-4">🎯 Opportunités du Jour</h2>

        <div className="space-y-3">
          {opportunities.map((client) => (
            <div
              key={client.organisation}
              className="
          flex
          justify-between
          items-center
          p-4
          bg-slate-50
          rounded-xl
        "
            >
              <div>
                <p className="font-semibold">{client.organisation}</p>

                <p className="text-sm text-gray-500">{client.action}</p>
              </div>

              <div className="text-right">
                <span
                  className="
              bg-red-100
              text-red-700
              px-3
              py-1
              rounded-lg
              font-semibold
            "
                >
                  {client.score_reactivation}
                </span>
              </div>
            </div>
          ))}
        </div>
      </div>
    </MainLayout>
  );
}
