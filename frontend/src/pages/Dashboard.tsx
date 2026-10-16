import MainLayout from "../layouts/MainLayout";
import {
  Users,
  Crown,
  AlertTriangle,
  DollarSign,
  TrendingDown,
  Zap,
  FileText,
} from "lucide-react";

import {
  BarChart,
  Bar,
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  PieChart,
  Pie,
  Cell,
  ResponsiveContainer,
  Tooltip,
  Legend,
} from "recharts";

import { useEffect, useState } from "react";
import axios from "axios";
import DataTable from "react-data-table-component";
import { Link } from "react-router-dom";

interface DashboardData {
  organisations: number;
  publications: number;
  premium: number;
  actives: number;
  occasionnelles: number;
  taux_appels_offres: number;
}

interface Insights {
  top_organisation: string;
  top_publications: number;

  top_secteur: string;
  top_secteur_total: number;

  top_ville: string;
  top_ville_total: number;
}

interface ActivitySummary {
  offres_emploi: number;
  appels_offres: number;
}

interface SegmentItem {
  segment: string;
  total: number;
}

interface RiskItem {
  risk: string;
  total: number;
}

interface RecommendationItem {
  organisation: string;
  rfm_score: number;
  predicted_churn: number;
  segment: string;
  priority: string;
  action: string;
}

interface TodayActionItem {
  organisation: string;
  predicted_churn: number;
  alert_level: string;
  action: string;
}

interface ExecutiveOverview {
  organisations: number;
  total_jobs: number;
  total_tenders: number;
  total_interactions: number;
}
const segmentData = [
  { name: "Premium", value: 5 },
  { name: "Actives", value: 8 },
  { name: "Occasionnelles", value: 3 },
  { name: "Inactives", value: 2 },
];

const churnData = [
  { name: "Actives", value: 12 },
  { name: "Occasionnelles", value: 4 },
  { name: "Inactives", value: 2 },
];

const COLORS = ["#3B82F6", "#10B981", "#F59E0B", "#EF4444"];

interface BusinessMetrics {
  offres: number;
  appels_offres: number;
  ca_ht: number;
  tva: number;
  ca_ttc: number;
}

interface TendersDashboard {
  total: number;
  organisations: number;
  villes: number;
  categories: number;
}
interface ActivityHistory {
  annee: number;
  jobs: number;
  tenders: number;
}
export default function Dashboard() {
  const [dashboard, setDashboard] = useState<DashboardData | null>(null);
  const [metrics, setMetrics] = useState<BusinessMetrics | null>(null);
  const [trends, setTrends] = useState([]);
  const [segments, setSegments] = useState<SegmentItem[]>([]);
  const [risks, setRisks] = useState<RiskItem[]>([]);
  const [recommendations, setRecommendations] = useState<RecommendationItem[]>(
    [],
  );
  const [todayActions, setTodayActions] = useState<TodayActionItem[]>([]);
  const [syncing, setSyncing] = useState(false);
  const [history, setHistory] = useState<ActivityHistory[]>([]);
  const [executive, setExecutive] = useState<ExecutiveOverview | null>(null);
  const [reactivationClients, setReactivationClients] = useState([]);
  const [executiveInsight, setExecutiveInsight] = useState("");

  useEffect(() => {
    axios
      .get("http://127.0.0.1:8000/api/client-segments")
      .then((res) => setSegments(res.data));

    axios
      .get("http://127.0.0.1:8000/api/client-risk")
      .then((res) => setRisks(res.data));

    axios
      .get("http://127.0.0.1:8000/api/recommendations")
      .then((res) => setRecommendations(res.data));

    axios
      .get("http://127.0.0.1:8000/api/business-metrics")
      .then((res) => setMetrics(res.data));

    axios
      .get("http://127.0.0.1:8000/api/trends")
      .then((res) => setTrends(res.data));

    axios
      .get("http://127.0.0.1:8000/api/dashboard")
      .then((res) => setDashboard(res.data));

    axios
      .get("http://127.0.0.1:8000/api/today-actions")
      .then((res) => setTodayActions(res.data));
    axios
      .get("http://127.0.0.1:8000/api/executive-overview")
      .then((res) => setExecutive(res.data));
    axios
      .get("http://127.0.0.1:8000/api/client-reactivation")
      .then((res) => setReactivationClients(res.data));
    axios
      .get(`http://127.0.0.1:8000/api/interaction-history`)
      .then((res) => setHistory(res.data));
    axios
      .get("http://127.0.0.1:8000/api/executive-insight")
      .then((res) => setExecutiveInsight(res.data.insight));
  }, []);

  const executiveKpis = [
    {
      title: "Organisations",
      value: executive?.organisations ?? 0,
      icon: Users,
    },

    {
      title: "Jobs Archives",
      value: executive?.total_jobs ?? 0,
      icon: FileText,
    },

    {
      title: "AO Archives",
      value: executive?.total_tenders ?? 0,
      icon: FileText,
    },

    {
      title: "Interactions",
      value: executive?.total_interactions ?? 0,
      icon: Zap,
    },

    {
      title: "Opportunités",
      value: reactivationClients.length,
      icon: Crown,
    },
  ];

  const handleSync = async () => {
    try {
      setSyncing(true);

      await axios.post("http://127.0.0.1:8000/api/sync");

      window.location.reload();
    } catch (error) {
      console.error(error);

      alert("Erreur de synchronisation");
    } finally {
      setSyncing(false);
    }
  };

  const priorityOrder: Record<string, number> = {
    Critique: 4,
    Haute: 3,
    Normale: 2,
    Faible: 1,
  };

  const sortedRecommendations = [...recommendations].sort((a: any, b: any) => {
    const priorityDiff = priorityOrder[b.priority] - priorityOrder[a.priority];

    if (priorityDiff !== 0) {
      return priorityDiff;
    }

    return b.predicted_churn - a.predicted_churn;
  });

  const opportunityColumns = [
    {
      name: "Organisation",

      cell: (row: RecommendationItem) => (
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

      sortable: true,
      grow: 3,
    },

    {
      name: "Score",
      selector: (row: RecommendationItem) => row.rfm_score,
      sortable: true,
      center: true,
    },

    {
      name: "Churn",

      sortable: true,

      cell: (row: RecommendationItem) => (
        <span
          className={
            row.predicted_churn >= 80
              ? "text-red-600 font-bold"
              : row.predicted_churn >= 60
                ? "text-orange-600 font-bold"
                : row.predicted_churn >= 30
                  ? "text-yellow-600 font-bold"
                  : "text-green-600 font-bold"
          }
        >
          {row.predicted_churn}%
        </span>
      ),

      center: true,
    },

    {
      name: "Segment",
      selector: (row: RecommendationItem) => row.segment,
      sortable: true,
      center: true,
      wrap: true
    },

    {
      name: "Priorité",

      cell: (row: RecommendationItem) => (
        <span
          className={
            row.priority === "Critique"
              ? "bg-red-100 text-red-700 px-2 py-1 rounded"
              : row.priority === "Haute"
                ? "bg-orange-100 text-orange-700 px-2 py-1 rounded"
                : row.priority === "Normale"
                  ? "bg-blue-100 text-blue-700 px-2 py-1 rounded"
                  : "bg-green-100 text-green-700 px-2 py-1 rounded"
          }
        >
          {row.priority}
        </span>
      ),

      center: true,
    },

    {
      name: "Action",

      selector: (row: RecommendationItem) => row.action,

      grow: 2,

      wrap: true,
    },
  ];
  return (
    <MainLayout>
      <h1 className="text-5xl font-bold mb-8">Malibaara Insights</h1>
      <p className="text-gray-500 mt-2 mb-8">
        Analyse des organisations, tendances de publication et opportunités
        commerciales.
      </p>

      <button
        onClick={handleSync}
        disabled={syncing}
        className={`
          px-4 py-2 rounded-xl mb-8 text-white
          ${
            syncing
              ? "bg-gray-500 cursor-not-allowed"
              : "bg-blue-600 hover:bg-blue-700"
          }
        `}
      >
        {syncing
          ? "⏳ Synchronisation en cours..."
          : "🔄 Synchroniser les offres"}
      </button>
      {syncing && (
        <p className="text-blue-600 mb-4">
          Mise à jour du moteur IA en cours...
        </p>
      )}
      <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-5 gap-6">
        {executiveKpis.map((kpi) => {
          const Icon = kpi.icon;

          return (
            <div key={kpi.title} className="bg-white rounded-2xl p-6 shadow-sm">
              <div className="flex items-center justify-between mb-4">
                <div className="flex items-center gap-2">
                  <Icon size={18} className="text-slate-500" />

                  <h3 className="text-sm font-medium text-slate-500">
                    {kpi.title}
                  </h3>
                </div>
              </div>

              <p className="text-3xl font-bold mt-4">{kpi.value}</p>
            </div>
          );
        })}
      </div>
      <div className="grid grid-cols-1 xl:grid-cols-3 gap-6 mt-8">
        <div className="xl:col-span-2 bg-white rounded-2xl p-6 shadow-sm">
          {/* Historique */}
          <h2 className="text-xl font-semibold mb-6">
            📈 Historique d'activité
          </h2>

          <ResponsiveContainer width="100%" height={350}>
            <BarChart data={history}>
              <XAxis dataKey="annee" />

              <YAxis />

              <Tooltip />

              <Legend />

              <Bar dataKey="jobs" fill="#2563eb" name="Jobs" />

              <Bar dataKey="tenders" fill="#f97316" name="AO" />
            </BarChart>
          </ResponsiveContainer>
        </div>

        <div className="bg-white rounded-2xl p-6 shadow-sm">
          {/* Insight IA */}
          <h2 className="text-xl font-semibold mb-4">🤖 Insight IA</h2>

          <div
            className="
          bg-blue-50
          border-l-4
          border-blue-500
          p-4
          rounded-xl
        "
          >
            <p className="text-slate-700 leading-8">{executiveInsight}</p>
          </div>
        </div>
      </div>

      <div className="mt-10">
        <h2 className="text-2xl font-bold mb-4">
          🩺 Santé du Portefeuille Clients
        </h2>

        <div className="grid grid-cols-1 xl:grid-cols-2 gap-6">
          {/* Risque */}

          <div className="bg-white rounded-2xl p-6 shadow-sm">
            <h3 className="text-xl font-semibold mb-4">🎯 Risque de Churn</h3>

            <div className="h-80">
              <ResponsiveContainer>
                <PieChart>
                  <Pie
                    data={risks}
                    dataKey="total"
                    nameKey="risk"
                    outerRadius={110}
                    label
                  >
                    {risks.map((_, index) => (
                      <Cell key={index} fill={COLORS[index % COLORS.length]} />
                    ))}
                  </Pie>

                  <Tooltip />
                </PieChart>
              </ResponsiveContainer>
            </div>
          </div>

          {/* Segmentation */}

          <div className="bg-white rounded-2xl p-6 shadow-sm">
            <h3 className="text-xl font-semibold mb-4">
              👥 Segmentation Clients
            </h3>

            <div className="h-80">
              <ResponsiveContainer>
                <PieChart>
                  <Pie
                    data={segments}
                    dataKey="total"
                    nameKey="segment"
                    outerRadius={110}
                    label
                  >
                    {segments.map((_, index) => (
                      <Cell key={index} fill={COLORS[index % COLORS.length]} />
                    ))}
                  </Pie>

                  <Tooltip />
                </PieChart>
              </ResponsiveContainer>
            </div>
          </div>
        </div>
      </div>

      <div className="space-y-3">
        <div className="bg-white rounded-2xl p-6 shadow-sm mt-8">
          <div className="flex justify-between items-center mb-6">
            <h2 className="text-xl font-semibold">
              🎯 Opportunités Commerciales
            </h2>

            <Link
              to="/reactivation-clients"
              className="
                text-blue-600
                hover:text-blue-800
                font-medium
                hover:underline
              "
            >
              Voir toutes les opportunités →
            </Link>
          </div>
          <div className="overflow-x-auto">
            <DataTable
              columns={opportunityColumns}
              data={sortedRecommendations.slice(0, 10)}
              pagination
              paginationPerPage={10}
              paginationRowsPerPageOptions={[10, 20, 50]}
              highlightOnHover
              striped
              responsive
              dense
            />
          </div>
        </div>
      </div>
    </MainLayout>
  );
}
