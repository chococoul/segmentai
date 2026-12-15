import MainLayout from "../layouts/MainLayout";
import { Area, AreaChart, ResponsiveContainer } from "recharts";
import { ArrowRight, RefreshCw, Sparkles } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import axios from "axios";
import { Link } from "react-router-dom";
import { apiUrl } from "../lib/api";
import { DEMO_MODE } from "../lib/demo";

import PortfolioHealth from "../components/portfolio/PortfolioHealth";
import type { PortfolioHealthData } from "../components/portfolio/PortfolioHealth";
import RiskSummaryCards from "../components/risk/RiskSummaryCards";
import Avatar from "../components/ui/Avatar";
import Badge from "../components/ui/Badge";
import type { BadgeTone } from "../components/ui/Badge";
import Card from "../components/ui/Card";
import Spinner from "../components/ui/Spinner";
import {
  formatCompactFcfa,
  formatDate,
} from "../components/risk/formatters";
import type { RiskSummary } from "../components/risk/types";
import { churnColor } from "../lib/seuils";

interface ClientScore {
  organisation: string;
  total_jobs: number;
  total_tenders: number;
  total_interactions: number;
  premiere_activite: string | null;
  derniere_activite: string | null;
  jours_depuis_pub: number;
  recency_score: number;
  frequency_score: number;
  monetary_score: number;
  rfm_score: number;
  predicted_churn: number;
  segment: string;
  priority: string;
  action: string;
  ca_estime: number;
  ca_estime_split: number;
  est_dormant: boolean;
  est_perdu: boolean;
  est_ferme: boolean;
  fermeture_candidate: boolean;
  activite_ailleurs: boolean;
  fermeture: string;
  rythme_jours: number | null;
  silence_norme: number;
  rythme_depasse: boolean;
  source_activite: string;
}

interface ActivityHistory {
  annee: number;
  jobs: number;
  tenders: number;
}

/*
 * Le « tracker » : chaque ligne porte un rail de couleur = son état. L'état est
 * dérivé du moteur (dormant d'abord, puis priorité), jamais inventé côté vue.
 */
function stateOf(row: ClientScore): { tone: BadgeTone; label: string; rail: string } {
  if (row.fermeture_candidate) {
    return { tone: "warning", label: "À vérifier", rail: "bg-warning" };
  }
  if (row.est_dormant) {
    return { tone: "danger", label: "Dormant", rail: "bg-danger" };
  }
  if (row.priority === "Critique") {
    return { tone: "danger", label: "Critique", rail: "bg-danger" };
  }
  if (row.priority === "Haute") {
    return { tone: "warning", label: "Haute", rail: "bg-warning" };
  }
  if (row.priority === "Normale") {
    return { tone: "info", label: "Normale", rail: "bg-info" };
  }
  return { tone: "success", label: "Actif", rail: "bg-success" };
}

/** Ordre d'urgence : dormant d'abord, puis priorité, puis RFM décroissant. */
function severity(row: ClientScore): number {
  if (row.fermeture_candidate) return 0;
  if (row.est_dormant) return 0;
  if (row.priority === "Critique") return 1;
  if (row.priority === "Haute") return 2;
  if (row.priority === "Normale") return 3;
  return 4;
}

export default function Dashboard() {
  const [portfolioHealth, setPortfolioHealth] =
    useState<PortfolioHealthData | null>(null);
  const [executiveInsight, setExecutiveInsight] = useState("");
  const [riskSummary, setRiskSummary] = useState<RiskSummary | null>(null);
  const [scores, setScores] = useState<ClientScore[]>([]);
  const [history, setHistory] = useState<ActivityHistory[]>([]);
  const [syncing, setSyncing] = useState(false);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);

  const loadData = async () => {
    setLoading(true);
    setLoadError(null);

    const calls = [
      ["portfolioHealth", axios.get(apiUrl("/api/portfolio-health"))],
      ["insight", axios.get(apiUrl("/api/executive-insight"))],
      ["riskSummary", axios.get(apiUrl("/api/risk-summary"))],
      ["scores", axios.get(apiUrl("/api/client-scores"))],
      ["history", axios.get(apiUrl("/api/interaction-history"))],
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
        case "portfolioHealth":
          setPortfolioHealth(data);
          break;
        case "insight":
          setExecutiveInsight(data.insight);
          break;
        case "riskSummary":
          setRiskSummary(data);
          break;
        case "scores":
          setScores(data);
          break;
        case "history":
          setHistory(data);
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

  const handleSync = async () => {
    try {
      setSyncing(true);
      await axios.post(apiUrl("/api/sync"));
      window.location.reload();
    } catch (error) {
      console.error(error);
      const detail = axios.isAxiosError(error)
        ? (error.response?.data as { detail?: string } | undefined)?.detail
        : undefined;
      window.alert(detail ?? "Erreur de synchronisation");
    } finally {
      setSyncing(false);
    }
  };

  // Le tracker ne montre que les comptes encore ouverts, classés par urgence.
  const tracked = useMemo(
    () =>
      scores
        .filter((row) => !row.est_ferme && !row.est_perdu)
        .sort((a, b) => severity(a) - severity(b) || b.rfm_score - a.rfm_score)
        .slice(0, 10),
    [scores],
  );

  // Le pouls : activité cumulée (jobs + AO) par année, en une seule courbe.
  const pulse = useMemo(
    () => history.map((h) => ({ annee: h.annee, total: h.jobs + h.tenders })),
    [history],
  );

  const organisations = portfolioHealth?.organisations;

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
        <div className="mb-6 flex items-center gap-3 rounded-2xl border border-slate-200 bg-white px-5 py-4 text-sm text-slate-500">
          <Spinner size="sm" decorative />
          Chargement du pilotage…
        </div>
      )}

      {/* HÉRO — un seul chiffre + résumé IA + le pouls du portefeuille. */}
      <section className="relative overflow-hidden rounded-3xl bg-gradient-to-br from-accent-dark via-ink to-darker p-8 text-white sm:p-10">
        <div className="flex flex-wrap items-start justify-between gap-8">
          <div>
            <div className="flex flex-wrap items-center gap-3">
              <h1 className="font-display text-4xl font-bold tracking-tight">
                Pilotage
              </h1>
              {!DEMO_MODE && (
                <button
                  type="button"
                  onClick={handleSync}
                  disabled={syncing}
                  className={`inline-flex items-center gap-2 rounded-xl px-3 py-1.5 text-sm font-medium transition ${
                    syncing
                      ? "cursor-not-allowed bg-white/10 text-slate-300"
                      : "bg-white/10 text-white hover:bg-white/20"
                  }`}
                >
                  <RefreshCw
                    size={15}
                    aria-hidden="true"
                    className={syncing ? "animate-spin" : undefined}
                  />
                  {syncing ? "Synchronisation…" : "Synchroniser"}
                </button>
              )}
            </div>

            <p className="mt-6 text-xs font-semibold uppercase tracking-[0.2em] text-accent-200">
              Portefeuille suivi
            </p>

            <div className="mt-3 flex items-baseline gap-3">
              <span className="font-display text-7xl font-bold leading-none tracking-tight">
                {organisations ?? "—"}
              </span>
              <span className="text-xl text-accent-100">organisations</span>
            </div>

            {riskSummary?.date_reference && (
              <p className="mt-4 text-sm text-slate-300">
                Données au {formatDate(riskSummary.date_reference)}.
              </p>
            )}
          </div>

          <div className="max-w-sm rounded-2xl bg-white/10 p-5 ring-1 ring-white/15 backdrop-blur">
            <p className="flex items-center gap-2 text-sm font-semibold text-accent-200">
              <Sparkles size={16} aria-hidden="true" />
              Résumé du jour
            </p>

            <p className="mt-2 text-sm leading-6 text-slate-200">
              {executiveInsight || "Calcul du résumé en cours…"}
            </p>

            <Link
              to="/"
              className="mt-3 inline-flex items-center gap-1 text-sm font-medium text-accent-200 transition hover:text-white"
            >
              Voir les actions
              <ArrowRight size={14} aria-hidden="true" />
            </Link>
          </div>
        </div>

        {/* Le pouls : une seule rivière d'activité. */}
        <div className="mt-8 h-16">
          <ResponsiveContainer width="100%" height="100%">
            <AreaChart data={pulse} margin={{ top: 0, right: 0, left: 0, bottom: 0 }}>
              <defs>
                <linearGradient id="pulseFill" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="0%" stopColor="#6576ff" stopOpacity={0.4} />
                  <stop offset="100%" stopColor="#6576ff" stopOpacity={0} />
                </linearGradient>
              </defs>
              <Area
                type="monotone"
                dataKey="total"
                stroke="#9cabff"
                strokeWidth={1.5}
                fill="url(#pulseFill)"
              />
            </AreaChart>
          </ResponsiveContainer>
        </div>
      </section>

      {/* LE TRACKER — la table est le produit. */}
      <Card
        className="mt-6"
        title={
          <span className="flex items-center gap-2">
            Comptes à suivre
            <span className="rounded-full bg-accent-dim px-2 py-0.5 text-xs font-semibold text-accent-dark">
              {tracked.length}
            </span>
          </span>
        }
        action={
          <Link
            to="/customers"
            className="inline-flex items-center gap-1 text-sm font-medium text-accent-dark hover:text-accent hover:underline"
          >
            Voir tous les comptes
            <ArrowRight size={14} aria-hidden="true" />
          </Link>
        }
        flush
      >
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="text-xs uppercase tracking-wider text-slate-400">
                <th className="w-3" />
                <th className="py-3 pl-4 text-left font-medium">Compte</th>
                <th className="py-3 pl-2 text-left font-medium">Volume</th>
                <th className="py-3 pl-2 text-left font-medium">CA estimé</th>
                <th className="py-3 pl-2 text-left font-medium">Churn</th>
                <th className="py-3 pl-2 text-left font-medium">État</th>
                <th className="py-3 pr-4 text-right font-medium">Silence</th>
              </tr>
            </thead>

            <tbody>
              {tracked.length === 0 && !loading && (
                <tr>
                  <td colSpan={7} className="py-6 text-center text-slate-500">
                    Aucun compte à suivre pour le moment.
                  </td>
                </tr>
              )}

              {tracked.map((row) => {
                const state = stateOf(row);

                return (
                  <tr
                    key={row.organisation}
                    className="border-t border-slate-100 transition-colors hover:bg-slate-50/70"
                  >
                    <td className="py-3 pl-1">
                      <span
                        aria-hidden="true"
                        className={`block h-9 w-1 rounded-full ${state.rail}`}
                      />
                    </td>

                    <td className="py-3 pl-3">
                      <div className="flex items-center gap-3">
                        <Avatar name={row.organisation} size="md" />
                        <div className="min-w-0">
                          <Link
                            to={`/clients/${encodeURIComponent(row.organisation)}`}
                            className="block truncate font-medium text-ink hover:underline"
                          >
                            {row.organisation}
                          </Link>
                          <p className="text-xs text-slate-400">
                            RFM {row.rfm_score}/15 · {row.segment}
                          </p>
                        </div>
                      </div>
                    </td>

                    <td className="py-3 pl-2 tabular-nums">
                      {row.total_interactions}
                    </td>

                    <td className="py-3 pl-2 tabular-nums text-slate-500">
                      {formatCompactFcfa(row.ca_estime_split)}
                    </td>

                    <td className="py-3 pl-2">
                      <span
                        className={`text-sm font-semibold tabular-nums ${churnColor(row.predicted_churn)}`}
                      >
                        {row.predicted_churn}%
                      </span>
                    </td>

                    <td className="py-3 pl-2">
                      <Badge tone={state.tone} dot>
                        {state.label}
                      </Badge>
                    </td>

                    <td className="py-3 pr-4 text-right text-slate-500 tabular-nums">
                      <span>{row.jours_depuis_pub} j</span>
                      {row.rythme_depasse && (
                        <span className="ml-1 inline-flex rounded-full bg-red-100 px-1.5 py-0.5 text-[10px] font-semibold text-red-700">
                          rythme
                        </span>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </Card>

      <RiskSummaryCards summary={riskSummary} />

      {/* Santé du portefeuille */}
      <section className="mt-8">
        <h2 className="mb-3 text-xl font-semibold text-slate-900">
          Santé du portefeuille
        </h2>

        {portfolioHealth && <PortfolioHealth health={portfolioHealth} />}
      </section>
    </MainLayout>
  );
}
