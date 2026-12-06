import MainLayout from "../layouts/MainLayout";
import {
  AlertTriangle,
  Building2,
  CalendarClock,
  RotateCcw,
} from "lucide-react";
import type { LucideIcon } from "lucide-react";
import { useEffect, useState } from "react";
import axios from "axios";
import { Link } from "react-router-dom";
import { apiUrl } from "../lib/api";
import { churnColor } from "../lib/seuils";
import { formatCompactFcfa } from "../components/risk/formatters";
import Avatar from "../components/ui/Avatar";
import Badge from "../components/ui/Badge";
import type { BadgeTone } from "../components/ui/Badge";
import Card from "../components/ui/Card";

interface AlertItem {
  organisation: string;
  predicted_churn: number;
  alert_level: string;
  action: string;
  rfm_score: number;
  jours_depuis_pub: number;
  ca_estime_split: number;
  est_dormant: boolean;
  rythme_jours: number | null;
  silence_norme: number;
  rythme_depasse: boolean;
}

interface RelanceItem {
  organisation: string;
  total_jobs: number;
  total_tenders: number;
  total_interactions: number;
  premiere_activite: string;
  derniere_activite: string;
  priorite: string;
  action: string;
  jours_inactivite: number;
  score_reactivation: number;
  rfm_score: number;
  segment: string;
  ca_estime: number;
  ca_estime_split: number;
  est_dormant: boolean;
  rythme_jours: number | null;
  silence_norme: number;
  rythme_depasse: boolean;
}

interface EcheanceItem {
  organisation: string;
  nom_contrat: string;
  jours_restants: number | null;
  valeur_estimee: number;
  statut: string;
}

interface DormantItem {
  organisation: string;
  total_jobs: number;
  total_tenders: number;
  total_interactions: number;
  premiere_activite: string;
  derniere_activite: string;
  ca_estime: number;
  ca_estime_split: number;
  jours_depuis_pub: number;
  rfm_score: number;
  predicted_churn: number;
  segment: string;
  priority: string;
  action: string;
  est_dormant: boolean;
  rythme_jours: number | null;
  silence_norme: number;
  rythme_depasse: boolean;
}

/*
 * Le niveau d'alerte (`alert_level`) et la priorité de relance (`priorite`)
 * n'ont pas le même vocabulaire (Moyenne vs Normale) mais la même échelle de
 * gravité. On les ramène à un ton unique, aligné sur les seuils de churn.
 */
function levelTone(level: string): BadgeTone {
  if (level === "Critique") return "danger";
  if (level === "Haute") return "warning";
  if (level === "Moyenne" || level === "Normale") return "info";
  return "neutral";
}

function echeanceTone(jours: number | null): BadgeTone {
  if (jours === null) return "neutral";
  if (jours <= 30) return jours < 0 ? "danger" : "warning";
  return "info";
}

function joursLabel(jours: number | null): string {
  if (jours === null) return "—";
  if (jours < 0) return `expiré depuis ${-jours} j`;
  if (jours === 0) return "aujourd'hui";
  if (jours === 1) return "demain";
  return `dans ${jours} j`;
}

/** Couleur d'icône des compteurs : un ton par famille d'action. */
const CHIP_ICON_COLOR: Record<BadgeTone, string> = {
  success: "text-emerald-600",
  warning: "text-amber-600",
  danger: "text-red-600",
  info: "text-cyan-600",
  accent: "text-indigo-600",
  neutral: "text-slate-400",
};

export default function Aujourdhui() {
  const [alerts, setAlerts] = useState<AlertItem[]>([]);
  const [relances, setRelances] = useState<RelanceItem[]>([]);
  const [echeances, setEcheances] = useState<EcheanceItem[]>([]);
  const [dormants, setDormants] = useState<DormantItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadData = async () => {
    setLoading(true);
    setError(null);

    const settled = await Promise.allSettled([
      axios.get(apiUrl("/api/today-actions")),
      axios.get(apiUrl("/api/top-opportunities?limit=5")),
      axios.get(apiUrl("/api/contrats/echeances")),
      axios.get(apiUrl("/api/dormant-key-accounts?limit=5")),
    ]);

    const failed: string[] = [];
    if (settled[0].status === "fulfilled") setAlerts(settled[0].value.data);
    else failed.push("alertes");
    if (settled[1].status === "fulfilled") setRelances(settled[1].value.data);
    else failed.push("relances");
    if (settled[2].status === "fulfilled") setEcheances(settled[2].value.data);
    else failed.push("échéances");
    if (settled[3].status === "fulfilled") setDormants(settled[3].value.data);
    else failed.push("dormants");

    if (failed.length > 0) {
      setError(
        `Certaines données n'ont pas pu être chargées (${failed.join(
          ", ",
        )}). Les actions affichées peuvent être partielles.`,
      );
    }

    setLoading(false);
  };

  useEffect(() => {
    loadData();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const today = new Intl.DateTimeFormat("fr-FR", {
    weekday: "long",
    day: "numeric",
    month: "long",
  }).format(new Date());

  const chips: { label: string; count: number; icon: LucideIcon; tone: BadgeTone }[] = [
    { label: "Alertes", count: alerts.length, icon: AlertTriangle, tone: "danger" },
    { label: "Relances", count: relances.length, icon: RotateCcw, tone: "info" },
    { label: "Échéances", count: echeances.length, icon: CalendarClock, tone: "warning" },
    { label: "Dormants", count: dormants.length, icon: Building2, tone: "neutral" },
  ];

  const totalActions = alerts.length + relances.length + echeances.length + dormants.length;

  return (
    <MainLayout>
      <header className="mb-6">
        <h1 className="text-3xl font-bold text-slate-900 sm:text-4xl">
          Aujourd'hui
        </h1>
        <p className="mt-2 max-w-2xl text-sm text-slate-500">
          <span className="capitalize">{today}</span> · {totalActions} actions
          déduites des données, à confirmer par un humain avant tout contact.
        </p>
      </header>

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

      <div className="mb-6 grid grid-cols-2 gap-3 lg:grid-cols-4">
        {chips.map(({ label, count, icon: Icon, tone }) => (
          <div
            key={label}
            className="flex items-center gap-3 rounded-2xl border border-slate-200 bg-white p-4 shadow-sm"
          >
            <Icon size={20} aria-hidden="true" className={CHIP_ICON_COLOR[tone]} />
            <div className="min-w-0">
              <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                {label}
              </p>
              <p className="text-2xl font-bold tabular-nums">
                {loading ? "…" : count}
              </p>
            </div>
          </div>
        ))}
      </div>

      <div className="grid grid-cols-1 gap-6 xl:grid-cols-2">
        {/* Alertes : les comptes à regarder en premier, classés par gravité. */}
        <Card
          title={
            <span className="flex items-center gap-2">
              <AlertTriangle size={20} aria-hidden="true" className="text-danger" />
              Alertes
            </span>
          }
        >
          {alerts.length === 0 && !loading ? (
            <p className="text-sm text-slate-500">Aucune alerte pour le moment.</p>
          ) : (
            <ul className="divide-y divide-slate-100">
              {alerts.map((item) => (
                <li key={item.organisation} className="flex items-start gap-3 py-3 first:pt-0 last:pb-0">
                  <Avatar name={item.organisation} size="md" />
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <Link
                        to={`/clients/${encodeURIComponent(item.organisation)}`}
                        className="font-medium text-ink hover:underline"
                      >
                        {item.organisation}
                      </Link>
                      <Badge tone={levelTone(item.alert_level)} dot>
                        {item.alert_level}
                      </Badge>
                    </div>
                    <p className="mt-1 text-sm text-slate-500">{item.action}</p>
                    <p className="mt-1 flex flex-wrap items-center gap-2 text-xs text-slate-400">
                      <span>{item.jours_depuis_pub} j de silence</span>
                      {item.rythme_jours !== null && (
                        <span>
                          · rythme {item.rythme_jours} j (
                          {item.silence_norme.toFixed(1)}×)
                        </span>
                      )}
                      {item.rythme_depasse && (
                        <span className="rounded-full bg-red-100 px-1.5 py-0.5 font-semibold text-red-700">
                          Rythme dépassé
                        </span>
                      )}
                    </p>
                  </div>
                  <span
                    className={`shrink-0 text-sm font-bold tabular-nums ${churnColor(item.predicted_churn)}`}
                  >
                    {item.predicted_churn}%
                  </span>
                </li>
              ))}
            </ul>
          )}
        </Card>

        {/* Relances : comptes ouverts, silencieux depuis plus de 90 jours. */}
        <Card
          title={
            <span className="flex items-center gap-2">
              <RotateCcw size={20} aria-hidden="true" className="text-info" />
              Relances
            </span>
          }
        >
          {relances.length === 0 && !loading ? (
            <p className="text-sm text-slate-500">Aucune relance prioritaire.</p>
          ) : (
            <ul className="divide-y divide-slate-100">
              {relances.map((item) => (
                <li key={item.organisation} className="flex items-start gap-3 py-3 first:pt-0 last:pb-0">
                  <Avatar name={item.organisation} size="md" />
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <Link
                        to={`/clients/${encodeURIComponent(item.organisation)}`}
                        className="font-medium text-ink hover:underline"
                      >
                        {item.organisation}
                      </Link>
                      <Badge tone={levelTone(item.priorite)} dot>
                        {item.priorite}
                      </Badge>
                    </div>
                    <p className="mt-1 text-sm text-slate-500">{item.action}</p>
                    <p className="mt-1 flex flex-wrap items-center gap-2 text-xs text-slate-400">
                      <span>{formatCompactFcfa(item.ca_estime_split)}</span>
                      <span>
                        · RFM {item.rfm_score}/15 · {item.segment}
                      </span>
                      {item.rythme_depasse && (
                        <span className="rounded-full bg-red-100 px-1.5 py-0.5 font-semibold text-red-700">
                          Rythme dépassé
                        </span>
                      )}
                    </p>
                  </div>
                  <span className="shrink-0 text-sm text-slate-500">
                    {item.jours_inactivite} j
                  </span>
                </li>
              ))}
            </ul>
          )}
        </Card>

        {/* Échéances : contrats qui arrivent à terme, hors renouvelés/résiliés. */}
        <Card
          title={
            <span className="flex items-center gap-2">
              <CalendarClock size={20} aria-hidden="true" className="text-warning" />
              Échéances de contrat
            </span>
          }
        >
          {echeances.length === 0 && !loading ? (
            <p className="text-sm text-slate-500">Aucune échéance proche.</p>
          ) : (
            <ul className="divide-y divide-slate-100">
              {echeances.map((item) => (
                <li key={`${item.organisation}-${item.nom_contrat}`} className="flex items-start gap-3 py-3 first:pt-0 last:pb-0">
                  <Avatar name={item.organisation} size="md" />
                  <div className="min-w-0 flex-1">
                    <p className="font-medium text-ink">{item.organisation}</p>
                    <p className="mt-0.5 truncate text-sm text-slate-500">
                      {item.nom_contrat} · {formatCompactFcfa(item.valeur_estimee)}
                    </p>
                  </div>
                  <Badge tone={echeanceTone(item.jours_restants)}>
                    {joursLabel(item.jours_restants)}
                  </Badge>
                </li>
              ))}
            </ul>
          )}
        </Card>

        {/* Dormants : grands comptes à forte valeur, sans activité récente. */}
        <Card
          title={
            <span className="flex items-center gap-2">
              <Building2 size={20} aria-hidden="true" className="text-slate-400" />
              Grands comptes dormants
            </span>
          }
        >
          {dormants.length === 0 && !loading ? (
            <p className="text-sm text-slate-500">Aucun grand compte dormant.</p>
          ) : (
            <ul className="divide-y divide-slate-100">
              {dormants.map((item) => (
                <li key={item.organisation} className="flex items-start gap-3 py-3 first:pt-0 last:pb-0">
                  <Avatar name={item.organisation} size="md" />
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <Link
                        to={`/clients/${encodeURIComponent(item.organisation)}`}
                        className="font-medium text-ink hover:underline"
                      >
                        {item.organisation}
                      </Link>
                    </div>
                    <p className="mt-1 text-sm text-slate-500">
                      {formatCompactFcfa(item.ca_estime_split)} · RFM{" "}
                      {item.rfm_score}/15 · {item.segment}
                    </p>
                    <p className="mt-0.5 text-xs text-slate-400">
                      Churn {item.predicted_churn}% · {item.jours_depuis_pub} j de
                      silence
                      {item.rythme_depasse ? " · rythme dépassé" : ""}
                    </p>
                  </div>
                  <span className="shrink-0 text-sm text-slate-500">
                    {item.jours_depuis_pub} j
                  </span>
                </li>
              ))}
            </ul>
          )}
        </Card>
      </div>
    </MainLayout>
  );
}
