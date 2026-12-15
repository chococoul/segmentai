import { useEffect, useState } from "react";
import MainLayout from "../layouts/MainLayout";
import Spinner from "../components/ui/Spinner";
import DataTable from "react-data-table-component";
import axios from "axios";
import { apiUrl } from "../lib/api";
import { useCompactLayout } from "../lib/useCompactLayout";
import { CHURN_SEUILS } from "../lib/seuils";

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

function opportunityBadge(score: number): string {
  if (score >= CHURN_SEUILS.critique) return "bg-red-100 text-red-700";
  if (score >= CHURN_SEUILS.haute) return "bg-orange-100 text-orange-700";
  if (score >= CHURN_SEUILS.normale) return "bg-blue-100 text-blue-700";
  return "bg-green-100 text-green-700";
}

export default function Automations() {
  const [workflows, setWorkflows] = useState<WorkflowItem[]>([]);
  const [opportunities, setOpportunities] = useState<OpportunityItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const compact = useCompactLayout();

  const loadData = async () => {
    setLoading(true);
    setError(null);

    const [workflowsRes, oppsRes] = await Promise.allSettled([
      axios.get<WorkflowItem[]>(apiUrl("/api/automation-workflows")),
      axios.get<OpportunityItem[]>(apiUrl("/api/top-opportunities")),
    ]);

    if (workflowsRes.status === "fulfilled") {
      setWorkflows(workflowsRes.value.data);
    }
    if (oppsRes.status === "fulfilled") {
      setOpportunities(oppsRes.value.data);
    }

    if (workflowsRes.status === "rejected") {
      setError(
        "Impossible de joindre n8n : les workflows ne sont pas affichés. Vérifiez que le service est démarré.",
      );
    } else if (oppsRes.status === "rejected") {
      setError("Impossible de charger les opportunités du jour.");
    }

    setLoading(false);
  };

  useEffect(() => {
    loadData();
    // eslint-disable-next-line react-hooks/exhaustive-deps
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

  // Aucune date inventée : on prend la plus récente réellement renvoyée.
  const latestUpdate = workflows
    .map((workflow) => workflow.updated_at?.substring(0, 10))
    .filter(Boolean)
    .sort()
    .at(-1);
  return (
    <MainLayout>
      {error && (
        <div
          role="alert"
          className="mb-6 flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-amber-300 bg-amber-50 px-5 py-4 text-amber-800"
        >
          <p className="text-sm">{error}</p>
          <button
            type="button"
            onClick={loadData}
            className="rounded-lg bg-amber-600 px-3 py-1.5 text-sm font-medium text-white hover:bg-amber-700"
          >
            Réessayer
          </button>
        </div>
      )}

      {loading && !error && (
        <div className="mb-6 flex items-center gap-3 rounded-2xl border border-slate-200 bg-white px-5 py-4 text-sm text-slate-500">
          <Spinner size="sm" decorative />
          Chargement des automatisations…
        </div>
      )}

      <h1 className="mb-2 text-3xl font-bold sm:text-4xl">⚙️ Automatisations</h1>

      <p className="text-slate-500 mb-6">
        Gestion des workflows automatisés et intégration n8n.
      </p>

      {/*
        Ces quatre tuiles ne montrent que ce que l'API renvoie. Les anciennes
        « Exécutions planifiées : Quotidien » et « Taux de succès : 100 % »
        étaient écrites en dur : elles n'avaient aucune source.
      */}
      <div className="mb-8 grid grid-cols-2 gap-4 md:grid-cols-4 md:gap-6">
        <div className="rounded-2xl bg-white p-4 shadow-sm sm:p-6">
          <p className="text-sm text-slate-500">Workflows</p>

          <p className="mt-2 text-3xl font-bold tabular-nums">
            {workflows.length}
          </p>
        </div>

        <div className="rounded-2xl bg-white p-4 shadow-sm sm:p-6">
          <p className="text-sm text-slate-500">Actifs</p>

          <p className="mt-2 text-3xl font-bold tabular-nums text-green-600">
            {activeWorkflows}
          </p>
        </div>

        <div className="rounded-2xl bg-white p-4 shadow-sm sm:p-6">
          <p className="text-sm text-slate-500">Inactifs</p>

          <p className="mt-2 text-3xl font-bold tabular-nums">
            {workflows.length - activeWorkflows}
          </p>
        </div>

        <div className="rounded-2xl bg-white p-4 shadow-sm sm:p-6">
          <p className="text-sm text-slate-500">Dernière mise à jour</p>

          <p className="mt-2 text-3xl font-bold tabular-nums">
            {latestUpdate ?? "—"}
          </p>
        </div>
      </div>

      <div className="mb-8 rounded-2xl bg-white p-4 shadow-sm sm:p-6">
        <h2 className="mb-4 text-xl font-semibold">🤖 Workflow du jour</h2>

        {workflows[0] ? (
          <div className="rounded-xl border-l-4 border-blue-500 bg-blue-50 p-4">
            <p className="font-medium">{workflows[0].nom}</p>

            <p className="mt-2 text-sm text-slate-600">
              Statut {workflows[0].statut.toLowerCase()} · dernière mise à jour
              le {workflows[0].updated_at?.substring(0, 10) ?? "date inconnue"}.
            </p>
          </div>
        ) : (
          <p className="text-sm text-slate-500">
            Aucun workflow n'est remonté par n8n pour le moment. Cette page lit
            l'instance ; elle ne la modifie pas.
          </p>
        )}
      </div>

      <div className="bg-white rounded-2xl p-6 shadow-sm">
        <h2 className="text-xl font-semibold mb-6">📋 Workflows</h2>

        {compact ? (
          <ul className="divide-y divide-slate-100">
            {workflows.length === 0 && (
              <li className="py-2 text-sm text-slate-500">
                Aucun workflow enregistré.
              </li>
            )}

            {workflows.map((workflow) => (
              <li key={workflow.id} className="py-3 first:pt-0 last:pb-0">
                <div className="flex items-start justify-between gap-3">
                  <p className="min-w-0 break-words font-medium">
                    {workflow.nom}
                  </p>

                  <span
                    className={`shrink-0 rounded px-2 py-0.5 text-xs ${
                      workflow.statut === "Actif"
                        ? "bg-green-100 text-green-700"
                        : "bg-red-100 text-red-700"
                    }`}
                  >
                    {workflow.statut}
                  </span>
                </div>

                <p className="mt-1 break-all text-xs text-slate-500">
                  {workflow.id}
                </p>

                <p className="mt-1 text-xs text-slate-500">
                  Créé le {workflow.created_at?.substring(0, 10)} · mis à jour le{" "}
                  {workflow.updated_at?.substring(0, 10)}
                </p>
              </li>
            ))}
          </ul>
        ) : (
          <DataTable
            columns={columns}
            data={workflows}
            pagination
            highlightOnHover
            striped
            responsive
            dense
          />
        )}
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
                  className={`${opportunityBadge(client.score_reactivation)} px-3 py-1 rounded-lg font-semibold`}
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
