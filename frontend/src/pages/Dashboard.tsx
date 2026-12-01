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
import {
  AlertTriangle,
  ArrowRight,
  Bot,
  Building2,
  FileText,
  RefreshCw,
  Sparkles,
  TrendingUp,
  Users,
} from "lucide-react";
import type { LucideIcon } from "lucide-react";

import { useEffect, useMemo, useState } from "react";
import axios from "axios";
import DataTable from "react-data-table-component";
import { Link } from "react-router-dom";
import { apiUrl } from "../lib/api";
import { useCompactLayout } from "../lib/useCompactLayout";
import { churnColor } from "../lib/seuils";

import PortfolioHealth from "../components/portfolio/PortfolioHealth";
import type { PortfolioHealthData } from "../components/portfolio/PortfolioHealth";
import DormantAccountsTable from "../components/risk/DormantAccountsTable";
import RiskSummaryCards from "../components/risk/RiskSummaryCards";
import StructuralLossesCard from "../components/risk/StructuralLossesCard";
import InfoTooltip from "../components/ui/InfoTooltip";
import {
  formatCompactFcfa,
  formatDate,
} from "../components/risk/formatters";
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
  jours_depuis_pub: number;
  est_dormant: boolean;
}

const COLORS = ["#3B82F6", "#10B981", "#F59E0B", "#EF4444"];

const PRIORITY_ORDER: Record<string, number> = {
  Critique: 4,
  Haute: 3,
  Normale: 2,
  Faible: 1,
};

/** Les pourcentages de l'API sont des flottants : on les écrit à la française. */
function formatPct(value: number): string {
  return `${String(value).replace(".", ",")} %`;
}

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

function Kpi({
  icon: Icon,
  label,
  value,
  detail,
  hint,
  tone = "light",
}: {
  icon: LucideIcon;
  label: string;
  value: string | number;
  detail?: string;
  /** Explication courte affichée au survol du libellé. */
  hint?: string;
  tone?: "light" | "dark";
}) {
  const labelClass =
    tone === "dark"
      ? "text-xs text-blue-100 sm:text-sm"
      : "text-xs text-slate-500 sm:text-sm";

  return (
    <div
      className={
        tone === "dark"
          ? "rounded-2xl bg-white/10 p-4 backdrop-blur"
          : "rounded-2xl border border-slate-200 bg-white p-5 shadow-sm"
      }
    >
      <div className="flex items-center gap-2">
        <Icon
          size={16}
          aria-hidden="true"
          className={tone === "dark" ? "text-blue-200" : "text-slate-400"}
        />

        {hint ? (
          <InfoTooltip
            align="left"
            label={`Comprendre : ${label}`}
            trigger={<span className={labelClass}>{label}</span>}
          >
            {hint}
          </InfoTooltip>
        ) : (
          <p className={labelClass}>{label}</p>
        )}
      </div>

      <p
        className={`mt-2 break-words text-2xl font-bold tabular-nums sm:text-3xl ${
          tone === "dark" ? "text-white" : "text-slate-900"
        }`}
      >
        {value}
      </p>

      {detail && (
        <p
          className={`mt-1 text-xs ${
            tone === "dark" ? "text-blue-200" : "text-slate-500"
          }`}
        >
          {detail}
        </p>
      )}
    </div>
  );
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
  const [portfolioHealth, setPortfolioHealth] =
    useState<PortfolioHealthData | null>(null);
  const [executiveInsight, setExecutiveInsight] = useState("");
  const [riskSummary, setRiskSummary] = useState<RiskSummary | null>(null);
  const [dormantAccounts, setDormantAccounts] = useState<DormantAccount[]>([]);
  const [structuralLosses, setStructuralLosses] = useState<StructuralLoss[]>(
    [],
  );
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const compact = useCompactLayout();

  const loadData = async () => {
    setLoading(true);
    setLoadError(null);

    const calls = [
      ["segments", axios.get(apiUrl("/api/client-segments"))],
      ["risks", axios.get(apiUrl("/api/client-risk"))],
      ["recommendations", axios.get(apiUrl("/api/recommendations"))],
      ["metrics", axios.get(apiUrl("/api/business-metrics"))],
      ["dashboard", axios.get(apiUrl("/api/dashboard"))],
      ["portfolioHealth", axios.get(apiUrl("/api/portfolio-health"))],
      ["history", axios.get(apiUrl("/api/interaction-history"))],
      ["insight", axios.get(apiUrl("/api/executive-insight"))],
      ["riskSummary", axios.get(apiUrl("/api/risk-summary"))],
      [
        "dormantAccounts",
        axios.get(apiUrl("/api/dormant-key-accounts?limit=10")),
      ],
      ["structuralLosses", axios.get(apiUrl("/api/structural-losses"))],
    ] as const;

    const settled = await Promise.allSettled(calls.map(([, promise]) => promise));
    const failed: string[] = [];

    settled.forEach((result, index) => {
      const [key] = calls[index];

      if (result.status === "rejected") {
        failed.push(key);
        return;
      }

      const data = result.value.data;

      switch (key) {
        case "segments":
          setSegments(data);
          break;
        case "risks":
          setRisks(data);
          break;
        case "recommendations":
          setRecommendations(data);
          break;
        case "metrics":
          setMetrics(data);
          break;
        case "dashboard":
          setDashboard(data);
          break;
        case "portfolioHealth":
          setPortfolioHealth(data);
          break;
        case "history":
          setHistory(data);
          break;
        case "insight":
          setExecutiveInsight(data.insight);
          break;
        case "riskSummary":
          setRiskSummary(data);
          break;
        case "dormantAccounts":
          setDormantAccounts(data);
          break;
        case "structuralLosses":
          setStructuralLosses(data);
          break;
      }
    });

    if (failed.length > 0) {
      setLoadError(
        `Certaines données n'ont pas pu être chargées (${failed.length} source${
          failed.length > 1 ? "s" : ""
        } indisponible${failed.length > 1 ? "s" : ""}). Les chiffres affichés peuvent être partiels.`,
      );
    }

    setLoading(false);
  };

  useEffect(() => {
    loadData();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const activite = portfolioHealth?.activite;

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

      // Le backend renvoie un motif lisible (permission, source injoignable,
      // tableau vide) : on l'affiche au lieu d'un message générique.
      const detail = axios.isAxiosError(error)
        ? (error.response?.data as { detail?: string } | undefined)?.detail
        : undefined;

      window.alert(detail ?? "Erreur de synchronisation");
    } finally {
      setSyncing(false);
    }
  };

  const sortedRecommendations = useMemo(
    () =>
      [...recommendations].sort((a, b) => {
        const priorityDiff =
          (PRIORITY_ORDER[b.priority] ?? 0) - (PRIORITY_ORDER[a.priority] ?? 0);

        if (priorityDiff !== 0) {
          return priorityDiff;
        }

        return b.predicted_churn - a.predicted_churn;
      }),
    [recommendations],
  );

  const opportunityColumns = [
    {
      name: "Organisation",
      cell: (row: RecommendationItem) => (
        <Link
          to={`/clients/${encodeURIComponent(row.organisation)}`}
          className="font-medium text-blue-600 hover:underline"
        >
          {row.organisation}
        </Link>
      ),
      sortable: true,
      grow: 3,
      wrap: true,
    },
    {
      name: "Score RFM",
      selector: (row: RecommendationItem) => row.rfm_score,
      sortable: true,
      center: true,
      width: "110px",
    },
    {
      name: "Risque",
      sortable: true,
      center: true,
      cell: (row: RecommendationItem) => (
        <span className={`font-bold ${churnColor(row.predicted_churn)}`}>
          {row.predicted_churn}%
        </span>
      ),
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
              ? "rounded bg-red-100 px-2 py-1 text-red-700"
              : row.priority === "Haute"
                ? "rounded bg-orange-100 px-2 py-1 text-orange-700"
                : row.priority === "Normale"
                  ? "rounded bg-blue-100 px-2 py-1 text-blue-700"
                  : "rounded bg-green-100 px-2 py-1 text-green-700"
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
      {loadError && (
        <div
          role="alert"
          className="mb-6 flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-amber-300 bg-amber-50 px-5 py-4 text-amber-800"
        >
          <p className="text-sm">{loadError}</p>
          <button
            type="button"
            onClick={loadData}
            className="rounded-lg bg-amber-600 px-3 py-1.5 text-sm font-medium text-white hover:bg-amber-700"
          >
            Réessayer
          </button>
        </div>
      )}

      {loading && !loadError && (
        <div className="mb-6 rounded-2xl border border-slate-200 bg-white px-5 py-4 text-sm text-slate-500">
          Chargement du tableau de bord…
        </div>
      )}

      <header className="mb-6 flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
        <div>
          <h1 className="text-3xl font-bold text-slate-900 sm:text-4xl">
            Tableau de bord
          </h1>

          <p className="mt-2 max-w-2xl text-sm text-slate-500">
            Vue consolidée du portefeuille et du flux de publications.
            {riskSummary?.date_reference && (
              <> Données au {formatDate(riskSummary.date_reference)}.</>
            )}
          </p>
        </div>

        <button
          type="button"
          onClick={handleSync}
          disabled={syncing}
          className={`inline-flex shrink-0 items-center justify-center gap-2 rounded-xl px-4 py-2 text-sm font-medium text-white transition ${
            syncing
              ? "cursor-not-allowed bg-slate-400"
              : "bg-blue-600 hover:bg-blue-700"
          }`}
        >
          <RefreshCw
            size={16}
            aria-hidden="true"
            className={syncing ? "animate-spin" : undefined}
          />
          {syncing ? "Synchronisation…" : "Synchroniser les offres"}
        </button>
      </header>

      {/* Portefeuille : le chiffre de tête, puis les quatre statuts. */}
      <section className="rounded-3xl bg-gradient-to-br from-blue-900 via-slate-900 to-slate-900 p-6 text-white sm:p-8">
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div>
            <p className="text-xs font-semibold uppercase tracking-wider text-blue-200">
              Portefeuille suivi
            </p>

            <div className="mt-1 flex flex-wrap items-baseline gap-2">
              <span className="text-5xl font-bold tabular-nums">
                {portfolioHealth?.organisations ?? "—"}
              </span>
              <span className="text-xl text-blue-100">organisations</span>
            </div>
          </div>

          {activite && activite.actifs_ailleurs > 0 && (
            <p className="rounded-full bg-sky-400/15 px-3 py-1 text-sm text-sky-100">
              {activite.actifs_ailleurs} actives ailleurs, silencieuses ici
            </p>
          )}
        </div>

        <p className="mt-4 max-w-3xl text-sm leading-6 text-blue-100 sm:text-base">
          {activite ? (
            <>
              <b className="text-white">{activite.actifs}</b> actives (moins de
              90 jours), <b className="text-white">{activite.a_relancer}</b> à
              relancer (91 à 365 jours) et{" "}
              <b className="text-white">{activite.fermes}</b> fermées (aucune
              publication depuis 12 mois).
            </>
          ) : (
            "Chargement des chiffres du portefeuille…"
          )}
        </p>

        <div className="mt-6 grid grid-cols-2 gap-3 lg:grid-cols-4">
          <Kpi
            tone="dark"
            icon={TrendingUp}
            label="Actifs"
            value={activite?.actifs ?? "—"}
            detail="publication récente"
            hint="Comptes ayant publié une offre ou un appel d'offres il y a 90 jours ou moins."
          />
          <Kpi
            tone="dark"
            icon={Users}
            label="À relancer"
            value={activite?.a_relancer ?? "—"}
            detail="91 à 365 jours de silence"
            hint="Comptes encore ouverts dont la dernière publication date de 91 à 365 jours : le silence est installé, mais la relation est récupérable."
          />
          <Kpi
            tone="dark"
            icon={Building2}
            label="Sans activité 12 mois"
            value={riskSummary?.clients_fermes ?? activite?.fermes ?? "—"}
            detail={
              riskSummary
                ? `à vérifier · ${riskSummary.clients_perdus} fermeture${riskSummary.clients_perdus > 1 ? "s" : ""} confirmée${riskSummary.clients_perdus > 1 ? "s" : ""}`
                : "à vérifier, pas une preuve"
            }
            hint="Aucune publication depuis 12 mois et aucune activité trouvée ailleurs. C'est une déduction de silence : ces comptes sortent des relances mais restent à vérifier. Une fermeture confirmée par une preuve humaine est comptée à part."
          />
          <Kpi
            tone="dark"
            icon={Building2}
            label="Valeur estimée"
            value={formatCompactFcfa(riskSummary?.ca_total_estime)}
            detail="CA historique du portefeuille"
            hint="Chiffre d'affaires estimé à partir de toutes les publications historiques connues, y compris celles des comptes fermés."
          />
        </div>
      </section>

      {/* Flux courant : les publications en cours, pas l'historique. */}
      <section className="mt-6">
        <div className="mb-3 flex flex-wrap items-baseline justify-between gap-2">
          <h2 className="text-xl font-semibold text-slate-900">
            Flux de publications
          </h2>

          <p className="text-xs text-slate-500">
            {dashboard
              ? `${dashboard.offres_emploi} offres d'emploi et ${dashboard.appels_offres} appels d'offres référencés`
              : "Chargement du flux…"}
          </p>
        </div>

        <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
          <Kpi
            icon={FileText}
            label="Publications"
            value={dashboard?.publications ?? "—"}
            detail="offres d'emploi et appels d'offres"
            hint="Total des publications référencées dans le flux : offres d'emploi et appels d'offres confondus."
          />
          <Kpi
            icon={Users}
            label="Organisations"
            value={dashboard?.organisations ?? "—"}
            detail="ayant publié dans ce flux"
            hint="Nombre d'organisations distinctes qui publient dans le flux actuel. Une même organisation peut publier plusieurs fois."
          />
          <Kpi
            icon={Sparkles}
            label="Part d'appels d'offres"
            value={
              dashboard ? formatPct(dashboard.taux_appels_offres) : "—"
            }
            detail={
              dashboard
                ? `${dashboard.appels_offres} appels sur ${dashboard.publications} publications`
                : undefined
            }
            hint="Poids des appels d'offres dans le flux. Un appel d'offres vaut plus cher qu'une offre d'emploi, mais le volume d'offres mesure aussi la vitalité du marché."
          />
          <Kpi
            icon={Building2}
            label="CA estimé"
            value={formatCompactFcfa(metrics?.ca_ht)}
            detail={`TTC ${formatCompactFcfa(metrics?.ca_ttc)}`}
            hint="CA estimé du flux courant, à partir d'un prix unitaire par type de publication. C'est une estimation, pas une facturation."
          />
        </div>

        {dashboard && (
          <p className="mt-3 text-xs text-slate-500">
            Volume de publications : {dashboard.premium} Fréquents ·{" "}
            {dashboard.actives} Réguliers · {dashboard.occasionnelles}{" "}
            Occasionnels.
          </p>
        )}
      </section>

      {/* Résumé exécutif : chaque phrase est calculée côté API. */}
      <section className="mt-6 rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
        <div className="flex items-center gap-2">
          <Bot size={20} aria-hidden="true" className="text-blue-600" />

          <h2 className="text-xl font-semibold text-slate-900">
            Résumé exécutif
          </h2>
        </div>

        <p className="mt-3 text-sm leading-7 text-slate-700 sm:text-base">
          {executiveInsight || "Calcul du résumé en cours…"}
        </p>

        <p className="mt-3 text-xs text-slate-400">
          Texte généré à partir des données du jour ; aucune tendance n'est
          annoncée sans mesure.
        </p>
      </section>

      <RiskSummaryCards summary={riskSummary} />

      {/* Trois angles d'action, dérivés des recommandations ouvertes. */}
      <div className="mt-8 grid grid-cols-1 gap-4 md:grid-cols-3">
        <div className="rounded-2xl border border-red-200 bg-red-50 p-5">
          <div className="flex items-center justify-between gap-2 text-red-700">
            <h3 className="font-semibold">
              <InfoTooltip
                align="left"
                label="Comprendre : Déjà silencieux"
                trigger={<span>Déjà silencieux</span>}
              >
                Comptes ouverts sans aucune publication depuis 6 mois ou plus.
                Le silence est mesuré sur la dernière publication connue, pas
                sur une absence de réponse.
              </InfoTooltip>
            </h3>
            <AlertTriangle size={20} aria-hidden="true" />
          </div>

          <p className="mt-3 text-3xl font-bold tabular-nums text-red-700">
            {silentClients}
          </p>

          <p className="mt-1 text-sm text-red-700/80">
            comptes sans activité depuis 6 mois ou plus, dont{" "}
            <b>{silentOverYear}</b> depuis plus d'un an
          </p>
        </div>

        <div className="rounded-2xl border border-amber-200 bg-amber-50 p-5">
          <div className="flex items-center justify-between gap-2 text-amber-700">
            <h3 className="font-semibold">
              <InfoTooltip
                align="left"
                label="Comprendre : Actifs mais à risque"
                trigger={<span>Actifs mais à risque</span>}
              >
                Comptes ayant publié dans les 6 derniers mois, mais à volume
                faible ou en baisse : la relation tient encore, elle se
                fragilise.
              </InfoTooltip>
            </h3>
            <TrendingUp size={20} aria-hidden="true" />
          </div>

          <p className="mt-3 text-3xl font-bold tabular-nums text-amber-700">
            {activeAtRisk}
          </p>

          <p className="mt-1 text-sm text-amber-700/80">
            comptes encore actifs ces 6 derniers mois, mais à volume faible
          </p>
        </div>

        <div className="rounded-2xl border border-emerald-200 bg-emerald-50 p-5">
          <div className="flex items-center justify-between gap-2 text-emerald-700">
            <h3 className="font-semibold">
              <InfoTooltip
                align="left"
                label="Comprendre : Potentiel de croissance"
                trigger={<span>Potentiel de croissance</span>}
              >
                Comptes encore ouverts qui pourraient rejoindre le segment VIP
                au vu de leur volume et de leur régularité. Un objectif de
                développement, pas une promesse.
              </InfoTooltip>
            </h3>
            <Sparkles size={20} aria-hidden="true" />
          </div>

          <p className="mt-3 text-3xl font-bold tabular-nums text-emerald-700">
            {futureVipCount}
          </p>

          <p className="mt-1 text-sm text-emerald-700/80">
            comptes ouverts pouvant rejoindre le segment VIP · {vipCount} VIP
            aujourd'hui
          </p>
        </div>
      </div>

      {/* Santé du portefeuille */}
      <section className="mt-8">
        <h2 className="mb-3 text-xl font-semibold text-slate-900">
          Santé du portefeuille
        </h2>

        {portfolioHealth && <PortfolioHealth health={portfolioHealth} />}
      </section>

      {/* Comptes à traiter et pertes documentées */}
      <div className="mt-8 grid grid-cols-1 gap-6 xl:grid-cols-3">
        <div className="xl:col-span-2">
          <DormantAccountsTable accounts={dormantAccounts} limit={10} />
        </div>

        <StructuralLossesCard losses={structuralLosses} limit={5} />
      </div>

      {/* Opportunités commerciales */}
      <section className="mt-8 rounded-2xl border border-slate-200 bg-white p-4 shadow-sm sm:p-6">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
          <h2 className="text-xl font-semibold text-slate-900">
            Opportunités commerciales
          </h2>

          <Link
            to="/reactivation-clients"
            className="inline-flex items-center gap-1 text-sm font-medium text-blue-600 hover:text-blue-800 hover:underline"
          >
            Voir toutes les opportunités
            <ArrowRight size={16} aria-hidden="true" />
          </Link>
        </div>

        {compact ? (
          <div>
            {sortedRecommendations.length === 0 && (
              <p className="text-sm text-slate-500">
                Aucune opportunité à traiter pour le moment.
              </p>
            )}

            <ul className="divide-y divide-slate-100">
              {sortedRecommendations.slice(0, 10).map((row) => (
                <li key={row.organisation} className="py-3 first:pt-0 last:pb-0">
                  <div className="flex items-start justify-between gap-3">
                    <Link
                      to={`/clients/${encodeURIComponent(row.organisation)}`}
                      className="min-w-0 font-medium text-blue-600 hover:underline"
                    >
                      {row.organisation}
                    </Link>

                    <span
                      className={`shrink-0 rounded px-2 py-0.5 text-xs ${
                        row.priority === "Critique"
                          ? "bg-red-100 text-red-700"
                          : row.priority === "Haute"
                            ? "bg-orange-100 text-orange-700"
                            : row.priority === "Normale"
                              ? "bg-blue-100 text-blue-700"
                              : "bg-green-100 text-green-700"
                      }`}
                    >
                      {row.priority}
                    </span>
                  </div>

                  <div className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 text-sm text-slate-600">
                    <span>
                      RFM <b className="tabular-nums">{row.rfm_score}</b>
                    </span>

                    <span>
                      Risque{" "}
                      <b
                        className={`tabular-nums ${churnColor(row.predicted_churn)}`}
                      >
                        {row.predicted_churn}%
                      </b>
                    </span>

                    <span className="rounded-full bg-slate-100 px-2 py-0.5 text-xs text-slate-600">
                      {row.segment}
                    </span>
                  </div>

                  <p className="mt-2 text-sm text-slate-500">{row.action}</p>
                </li>
              ))}
            </ul>
          </div>
        ) : (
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
        )}
      </section>

      {/* Historique */}
      <section className="mt-8 rounded-2xl border border-slate-200 bg-white p-4 shadow-sm sm:p-6">
        <h2 className="mb-4 text-xl font-semibold text-slate-900">
          Historique d'activité
        </h2>

        <div className="h-80 w-full">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={history}>
              <XAxis dataKey="annee" />
              <YAxis width={48} />
              <Tooltip />
              <Legend />
              <Bar dataKey="jobs" fill="#2563eb" name="Offres d'emploi" />
              <Bar dataKey="tenders" fill="#f97316" name="Appels d'offres" />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </section>

      {/* Risque et segmentation : portefeuille ouvert uniquement. */}
      <div className="mt-6 grid grid-cols-1 gap-6 xl:grid-cols-2">
        <section className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm sm:p-6">
          <div className="mb-2 flex flex-wrap items-baseline justify-between gap-2">
            <h2 className="text-xl font-semibold text-slate-900">
              Risque de churn
            </h2>
            <p className="text-xs text-slate-500">comptes ouverts uniquement</p>
          </div>

          <div className={compact ? "h-48" : "h-80"}>
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie
                  data={risks}
                  dataKey="total"
                  nameKey="risk"
                  outerRadius="80%"
                  label={!compact}
                >
                  {risks.map((_, index) => (
                    <Cell key={index} fill={COLORS[index % COLORS.length]} />
                  ))}
                </Pie>
                <Tooltip />
              </PieChart>
            </ResponsiveContainer>
          </div>

          {compact && (
            <ul className="mt-4 space-y-2">
              {risks.map((row, index) => (
                <li
                  key={row.risk}
                  className="flex items-center justify-between gap-3 text-sm"
                >
                  <span className="flex min-w-0 items-center gap-2 text-slate-600">
                    <span
                      className="h-2.5 w-2.5 shrink-0 rounded-full"
                      style={{ background: COLORS[index % COLORS.length] }}
                      aria-hidden="true"
                    />
                    <span className="min-w-0 break-words">{row.risk}</span>
                  </span>

                  <b className="shrink-0 tabular-nums">{row.total}</b>
                </li>
              ))}
            </ul>
          )}
        </section>

        <section className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm sm:p-6">
          <div className="mb-2 flex flex-wrap items-baseline justify-between gap-2">
            <h2 className="text-xl font-semibold text-slate-900">
              Segmentation clients
            </h2>
            <p className="text-xs text-slate-500">comptes ouverts uniquement</p>
          </div>

          <div className={compact ? "h-48" : "h-80"}>
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie
                  data={segments}
                  dataKey="total"
                  nameKey="segment"
                  outerRadius="80%"
                  label={!compact}
                >
                  {segments.map((_, index) => (
                    <Cell key={index} fill={COLORS[index % COLORS.length]} />
                  ))}
                </Pie>
                <Tooltip />
              </PieChart>
            </ResponsiveContainer>
          </div>

          {compact && (
            <ul className="mt-4 space-y-2">
              {segments.map((row, index) => (
                <li
                  key={row.segment}
                  className="flex items-center justify-between gap-3 text-sm"
                >
                  <span className="flex min-w-0 items-center gap-2 text-slate-600">
                    <span
                      className="h-2.5 w-2.5 shrink-0 rounded-full"
                      style={{ background: COLORS[index % COLORS.length] }}
                      aria-hidden="true"
                    />
                    <span className="min-w-0 break-words">{row.segment}</span>
                  </span>

                  <b className="shrink-0 tabular-nums">{row.total}</b>
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>
    </MainLayout>
  );
}
