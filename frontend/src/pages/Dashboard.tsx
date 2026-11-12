import MainLayout from "../layouts/MainLayout";
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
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
import { apiUrl } from "../lib/api";

import PortfolioHealth from "../components/portfolio/PortfolioHealth";
import type { PortfolioHealthData } from "../components/portfolio/PortfolioHealth";
import DormantAccountsTable from "../components/risk/DormantAccountsTable";
import RiskSummaryCards from "../components/risk/RiskSummaryCards";
import StructuralLossesCard from "../components/risk/StructuralLossesCard";
import { formatCompactFcfa } from "../components/risk/formatters";
import type {
  DormantAccount,
  RiskSummary,
  StructuralLoss,
} from "../components/risk/types";

interface DashboardData {
  organisations: number;
  publications: number;
  premium: number;
  actives: number;
  occasionnelles: number;
  taux_appels_offres: number;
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
  jours_depuis_pub: number;
  est_dormant: boolean;
}

const COLORS = ["#3B82F6", "#10B981", "#F59E0B", "#EF4444"];

interface BusinessMetrics {
  offres: number;
  appels_offres: number;
  ca_ht: number;
  tva: number;
  ca_ttc: number;
}

interface ActivityHistory {
  annee: number;
  jobs: number;
  tenders: number;
}
export default function Dashboard() {
  const [dashboard, setDashboard] = useState<DashboardData | null>(null);
  const [metrics, setMetrics] = useState<BusinessMetrics | null>(null);
  const [segments, setSegments] = useState<SegmentItem[]>([]);
  const [risks, setRisks] = useState<RiskItem[]>([]);
  const [recommendations, setRecommendations] = useState<RecommendationItem[]>(
    [],
  );
  const [syncing, setSyncing] = useState(false);
  const [history, setHistory] = useState<ActivityHistory[]>([]);
  const [reactivationClients, setReactivationClients] = useState([]);
  const [portfolioHealth, setPortfolioHealth] =
    useState<PortfolioHealthData | null>(null);
  const [executiveInsight, setExecutiveInsight] = useState("");
  const [riskSummary, setRiskSummary] = useState<RiskSummary | null>(null);
  const [dormantAccounts, setDormantAccounts] = useState<DormantAccount[]>([]);
  const [structuralLosses, setStructuralLosses] = useState<StructuralLoss[]>(
    [],
  );

  useEffect(() => {
    axios.get(apiUrl("/api/client-segments")).then((res) => setSegments(res.data));

    axios.get(apiUrl("/api/client-risk")).then((res) => setRisks(res.data));

    axios
      .get(apiUrl("/api/recommendations"))
      .then((res) => setRecommendations(res.data));

    axios
      .get(apiUrl("/api/business-metrics"))
      .then((res) => setMetrics(res.data));

    axios.get(apiUrl("/api/dashboard")).then((res) => setDashboard(res.data));

    axios
      .get(apiUrl("/api/portfolio-health"))
      .then((res) => setPortfolioHealth(res.data));

    axios
      .get(apiUrl("/api/client-reactivation"))
      .then((res) => setReactivationClients(res.data));

    axios
      .get(apiUrl("/api/interaction-history"))
      .then((res) => setHistory(res.data));

    axios
      .get(apiUrl("/api/executive-insight"))
      .then((res) => setExecutiveInsight(res.data.insight));

    axios
      .get(apiUrl("/api/risk-summary"))
      .then((res) => setRiskSummary(res.data));

    axios
      .get(apiUrl("/api/dormant-key-accounts?limit=10"))
      .then((res) => setDormantAccounts(res.data));

    axios
      .get(apiUrl("/api/structural-losses"))
      .then((res) => setStructuralLosses(res.data));
  }, []);

  const vipCount = recommendations.filter((r) => r.segment === "VIP").length;

  const futureVipCount = recommendations.filter(
    (r) => r.segment !== "VIP" && r.priority !== "Critique" && r.rfm_score >= 4,
  ).length;

  // `predicted_churn` est un palier heuristique (5/25/70/90), pas une
  // probabilité : 90 signifie « inactif depuis 180 jours ou plus », ou
  // « RFM très faible ». On sépare donc le silence déjà constaté du risque
  // réel, qui ne concerne que les comptes encore actifs.
  const silentClients = recommendations.filter(
    (r) => r.jours_depuis_pub >= 180,
  ).length;

  const silentOverYear = recommendations.filter(
    (r) => r.jours_depuis_pub >= 365,
  ).length;

  const activeAtRisk = recommendations.filter(
    (r) => r.jours_depuis_pub < 180 && r.predicted_churn >= 80,
  ).length;

  const handleSync = async () => {
    try {
      setSyncing(true);

      await axios.post(apiUrl("/api/sync"));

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

  const sortedRecommendations = [...recommendations].sort(
    (a: RecommendationItem, b: RecommendationItem) => {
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
      name: "Risque",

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
      wrap: true,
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
      <div className="bg-gradient-to-r from-blue-900 to-slate-900 rounded-3xl p-8 text-white">
        <h1 className="text-4xl font-bold">Tableau de bord</h1>

        <p className="mt-4 text-xl">
          SegmentAI a identifié {riskSummary?.clients_dormants ?? 0} grands
          comptes dormants à traiter en priorité.
        </p>

        <div className="grid grid-cols-1 md:grid-cols-4 gap-4 mt-6">
          <div className="bg-white/10 backdrop-blur rounded-2xl p-4">
            <p className="text-blue-100 text-sm">Réactivation</p>

            <p className="text-4xl font-bold mt-2">
              {reactivationClients.length}
            </p>

            <p className="text-sm text-blue-100 mt-2">entreprises</p>
          </div>

          <div className="bg-white/10 backdrop-blur rounded-2xl p-4">
            <p className="text-blue-100 text-sm">VIP</p>

            <p className="text-4xl font-bold mt-2">{vipCount}</p>

            <p className="text-sm text-blue-100 mt-2">comptes clés</p>
          </div>

          <div className="bg-white/10 backdrop-blur rounded-2xl p-4">
            <p className="text-blue-100 text-sm">Futurs VIP</p>

            <p className="text-4xl font-bold mt-2">{futureVipCount}</p>

            <p className="text-sm text-blue-100 mt-2">
              clients à fort potentiel
            </p>
          </div>

          <div className="bg-white/10 backdrop-blur rounded-2xl p-4">
            <p className="text-blue-100 text-sm">CA TTC</p>

            <p className="text-4xl font-bold mt-2">
              {formatCompactFcfa(metrics?.ca_ttc)}
            </p>

            <p className="text-sm text-blue-100 mt-2">activité totale</p>
          </div>
        </div>
      </div>
      <div className="bg-white rounded-3xl p-6 shadow-sm mt-6">
        <h2>Résumé Exécutif IA</h2>
        <p>
          SegmentAI a analysé {dashboard?.publications ?? 0} publications
          produites par {dashboard?.organisations ?? 0} organisations.
          {reactivationClients.length} entreprises nécessitent une relance.
          {futureVipCount} peuvent être promues vers un segment premium. La
          priorité du jour est de contacter les entreprises à risque élevé afin
          d'éviter une perte d'engagement.
        </p>
      </div>
      <div className="grid md:grid-cols-2 xl:grid-cols-4 gap-4 mt-8">
        <div className="bg-red-50 border border-red-200 rounded-2xl p-5">
          <h3 className="font-bold text-red-700">🚨 Déjà silencieux</h3>

          <p className="text-3xl font-bold mt-3">{silentClients}</p>

          <p>
            comptes sans activité depuis 6 mois ou plus, dont{" "}
            <b>{silentOverYear}</b> depuis plus d'un an
          </p>
        </div>

        <div className="bg-amber-50 border border-amber-200 rounded-2xl p-5">
          <h3 className="font-bold text-amber-700">
            ⏳ Actifs mais à risque
          </h3>

          <p className="text-3xl font-bold mt-3">{activeAtRisk}</p>

          <p>
            comptes encore actifs ces 6 derniers mois, mais à volume faible
          </p>
        </div>

        <div className="bg-green-50 border border-green-200 rounded-2xl p-5">
          <h3 className="font-bold text-green-700">
            ⭐ Opportunité de croissance
          </h3>

          <p className="text-3xl font-bold mt-3">{futureVipCount}</p>

          <p>entreprises peuvent devenir VIP</p>
        </div>
        <div className="bg-blue-50 border border-blue-200 rounded-2xl p-5">
          <h3 className="font-bold text-blue-700">💰 Potentiel détecté</h3>

          <p className="text-3xl font-bold mt-3">
            {formatCompactFcfa(riskSummary?.ca_dormant)}
          </p>

          <p>revenu estimé porté par les grands comptes dormants</p>
        </div>
      </div>

      <RiskSummaryCards summary={riskSummary} />

      <div className="grid grid-cols-1 xl:grid-cols-3 gap-6 mt-8">
        <div className="xl:col-span-2">
          <DormantAccountsTable accounts={dormantAccounts} limit={10} />
        </div>

        <StructuralLossesCard losses={structuralLosses} limit={5} />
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

        {portfolioHealth && (
          <div className="mb-6">
            <PortfolioHealth health={portfolioHealth} />
          </div>
        )}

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
