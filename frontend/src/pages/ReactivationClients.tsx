import { useEffect, useMemo, useState } from "react";
import axios from "axios";
import { Link } from "react-router-dom";
import {
  AlertTriangle,
  ArrowUpRight,
  CheckCircle2,
  Eye,
  MinusCircle,
  Search,
  Users,
} from "lucide-react";
import type { LucideIcon } from "lucide-react";

import MainLayout from "../layouts/MainLayout";
import Spinner from "../components/ui/Spinner";
import { apiUrl } from "../lib/api";
import { useCompactLayout } from "../lib/useCompactLayout";
import { churnColor } from "../lib/seuils";
import { formatCompactFcfa } from "../components/risk/formatters";
import Avatar from "../components/ui/Avatar";
import Badge from "../components/ui/Badge";
import type { BadgeTone } from "../components/ui/Badge";
import Card from "../components/ui/Card";
import InfoTooltip from "../components/ui/InfoTooltip";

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
  rfm_score: number;
  segment: string;
  ca_estime: number;
  ca_estime_split: number;
  est_dormant: boolean;
  activite_ailleurs: boolean;
  rythme_jours: number | null;
  silence_norme: number | null;
  rythme_depasse: boolean;
}

type PriorityFilter = "ALL" | "Critique" | "Haute" | "Normale" | "Faible";

const PRIORITIES: {
  key: Exclude<PriorityFilter, "ALL">;
  label: string;
  icon: LucideIcon;
  tone: BadgeTone;
}[] = [
  { key: "Critique", label: "Critiques", icon: AlertTriangle, tone: "danger" },
  { key: "Haute", label: "Hautes", icon: ArrowUpRight, tone: "warning" },
  { key: "Normale", label: "Normales", icon: MinusCircle, tone: "info" },
  { key: "Faible", label: "Faibles", icon: CheckCircle2, tone: "success" },
];

const PRIORITY_ORDER: Record<string, number> = {
  Critique: 4,
  Haute: 3,
  Normale: 2,
  Faible: 1,
};

/** Explication affichée au survol du badge « rythme ». */
function rhythmExplanation(client: ReactivationClient): string {
  const cycle =
    client.rythme_jours != null
      ? `${Math.round(client.rythme_jours)} j`
      : "cycle inconnu";
  const ratio =
    client.silence_norme != null
      ? `${client.silence_norme.toFixed(1)}×`
      : "ratio inconnu";

  return (
    `Rythme rompu : ${client.jours_inactivite} j de silence alors que le cycle ` +
    `habituel est de ${cycle} (seuil 1,5×, actuel ${ratio}). ` +
    `C'est un signal de relance, pas une fermeture.`
  );
}

const ICON_COLOR: Record<BadgeTone, string> = {
  success: "text-emerald-600",
  warning: "text-amber-600",
  danger: "text-red-600",
  info: "text-cyan-600",
  accent: "text-indigo-600",
  neutral: "text-slate-400",
};

function priorityTone(priorite: string): BadgeTone {
  if (priorite === "Critique") return "danger";
  if (priorite === "Haute") return "warning";
  if (priorite === "Normale") return "info";
  return "success";
}

/** Filtre « cheaters » : publient ailleurs mais plus sur Malibaara. */
function ActivityBadge() {
  return (
    <Badge tone="info" className="whitespace-nowrap">
      publie ailleurs
    </Badge>
  );
}

export default function ReactivationClients() {
  const [clients, setClients] = useState<ReactivationClient[]>([]);
  const [search, setSearch] = useState("");
  const [priorityFilter, setPriorityFilter] = useState<PriorityFilter>("ALL");
  const [onlyAilleurs, setOnlyAilleurs] = useState(false);
  const [page, setPage] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const compact = useCompactLayout();

  const PAGE_SIZE = 25;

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
    const base: Record<string, number> = {
      Critique: 0,
      Haute: 0,
      Normale: 0,
      Faible: 0,
    };

    for (const client of clients) {
      base[client.priorite] = (base[client.priorite] ?? 0) + 1;
    }

    return base;
  }, [clients]);

  const ailleursCount = useMemo(
    () => clients.filter((client) => client.activite_ailleurs).length,
    [clients],
  );

  const filteredClients = useMemo(() => {
    const query = search.trim().toLowerCase();

    return clients
      .filter(
        (client) =>
          !query || client.organisation.toLowerCase().includes(query),
      )
      .filter(
        (client) =>
          priorityFilter === "ALL" || client.priorite === priorityFilter,
      )
      .filter((client) => !onlyAilleurs || client.activite_ailleurs)
      .sort((a, b) => {
        const priorityDiff =
          (PRIORITY_ORDER[b.priorite] ?? 0) - (PRIORITY_ORDER[a.priorite] ?? 0);

        if (priorityDiff !== 0) {
          return priorityDiff;
        }

        return b.score_reactivation - a.score_reactivation;
      });
  }, [clients, search, priorityFilter, onlyAilleurs]);

  const pageCount = Math.max(1, Math.ceil(filteredClients.length / PAGE_SIZE));
  const currentPage = Math.min(page, pageCount - 1);
  const pagedClients = filteredClients.slice(
    currentPage * PAGE_SIZE,
    (currentPage + 1) * PAGE_SIZE,
  );

  const resetFilters = () => {
    setPriorityFilter("ALL");
    setOnlyAilleurs(false);
    setPage(0);
  };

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
        <h1 className="text-3xl font-bold text-slate-900 sm:text-4xl">
          Réactivation clients
        </h1>

        <p className="mt-2 max-w-3xl text-sm text-slate-500">
          Comptes encore ouverts, silencieux depuis plus de 90 jours. Un an de
          silence déclenche une <b>vérification humaine</b>, jamais une
          fermeture automatique. Les comptes perdus ou fermés confirmés sont
          exclus.
        </p>
      </header>

      <div className="mb-6 grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
        <button
          type="button"
          onClick={resetFilters}
          aria-pressed={priorityFilter === "ALL" && !onlyAilleurs}
          className={`flex items-center gap-3 rounded-2xl border bg-white p-4 text-left shadow-sm transition hover:border-slate-300 hover:shadow ${
            priorityFilter === "ALL" && !onlyAilleurs
              ? "border-accent ring-2 ring-accent/30"
              : "border-slate-200"
          }`}
        >
          <Users size={20} aria-hidden="true" className="text-slate-400" />
          <div className="min-w-0">
            <p className="truncate text-xs font-semibold uppercase tracking-wider text-slate-500">
              Tous
            </p>
            <p className="text-2xl font-bold tabular-nums text-slate-900">
              {clients.length}
            </p>
          </div>
        </button>

        {PRIORITIES.map(({ key, label, icon: Icon, tone }) => {
          const active = priorityFilter === key;

          return (
            <button
              key={key}
              type="button"
              onClick={() => {
                setPriorityFilter(active ? "ALL" : key);
                setPage(0);
              }}
              aria-pressed={active}
              className={`flex items-center gap-3 rounded-2xl border bg-white p-4 text-left shadow-sm transition hover:border-slate-300 hover:shadow ${
                active
                  ? "border-accent ring-2 ring-accent/30"
                  : "border-slate-200"
              }`}
            >
              <Icon
                size={20}
                aria-hidden="true"
                className={ICON_COLOR[tone]}
              />
              <div className="min-w-0">
                <p className="truncate text-xs font-semibold uppercase tracking-wider text-slate-500">
                  {label}
                </p>
                <p className="text-2xl font-bold tabular-nums text-slate-900">
                  {counts[key] ?? 0}
                </p>
              </div>
            </button>
          );
        })}

        <button
          type="button"
          onClick={() => {
            setOnlyAilleurs((value) => !value);
            setPage(0);
          }}
          aria-pressed={onlyAilleurs}
          className={`flex items-center gap-3 rounded-2xl border bg-white p-4 text-left shadow-sm transition hover:border-slate-300 hover:shadow ${
            onlyAilleurs
              ? "border-accent ring-2 ring-accent/30"
              : "border-slate-200"
          }`}
          title="Comptes qui publient ailleurs mais plus sur Malibaara"
        >
          <Eye size={20} aria-hidden="true" className="text-cyan-600" />
          <div className="min-w-0">
            <p className="truncate text-xs font-semibold uppercase tracking-wider text-slate-500">
              Publient ailleurs
            </p>
            <p className="text-2xl font-bold tabular-nums text-slate-900">
              {ailleursCount}
            </p>
          </div>
        </button>
      </div>

      <div className="mb-4 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <label className="relative w-full sm:max-w-md">
          <Search
            size={16}
            aria-hidden="true"
            className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-slate-400"
          />
          <input
            type="search"
            placeholder="Rechercher une organisation…"
            aria-label="Rechercher une organisation"
            className="w-full rounded-xl border border-slate-200 bg-white py-2 pl-9 pr-4 text-sm"
            value={search}
            onChange={(event) => {
              setSearch(event.target.value);
              setPage(0);
            }}
          />
        </label>

        <p className="text-sm text-slate-500">
          {filteredClients.length} compte
          {filteredClients.length > 1 ? "s" : ""}
          {priorityFilter !== "ALL" ? ` · priorité ${priorityFilter}` : ""}
          {onlyAilleurs ? " · publient ailleurs" : ""}
        </p>
      </div>

      {onlyAilleurs && (
        <div className="mb-4 rounded-xl border border-cyan-200 bg-cyan-50 px-4 py-3 text-sm text-cyan-800">
          Ces comptes publient ailleurs mais plus sur Malibaara. Ce sont des
          opportunités de reconquête, pas des comptes fermés : une preuve
          d'activité ailleurs les écarte de la file de vérification.
        </div>
      )}

      <Card flush>
        {loading ? (
          <div className="flex items-center gap-3 p-6 text-sm text-slate-500">
            <Spinner size="sm" decorative />
            Chargement…
          </div>
        ) : filteredClients.length === 0 ? (
          <p className="p-6 text-sm text-slate-500">
            Aucun compte ne correspond à ces filtres.
          </p>
        ) : compact ? (
          <ul className="divide-y divide-slate-100">
            {pagedClients.map((client) => (
              <li
                key={client.organisation}
                className="px-5 py-4 first:pt-0 last:pb-0"
              >
                <div className="flex items-start justify-between gap-3">
                  <div className="flex min-w-0 items-start gap-3">
                    <Avatar name={client.organisation} size="md" />
                    <div className="min-w-0">
                      <Link
                        to={`/clients/${encodeURIComponent(client.organisation)}`}
                        className="block truncate font-medium text-ink hover:underline"
                      >
                        {client.organisation}
                      </Link>
                      <p className="mt-0.5 text-xs text-slate-400">
                        RFM {client.rfm_score}/15 · {client.segment}
                      </p>
                    </div>
                  </div>

                  <Badge tone={priorityTone(client.priorite)} dot>
                    {client.priorite}
                  </Badge>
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
                    className={`font-bold tabular-nums ${churnColor(
                      client.score_reactivation,
                    )}`}
                  >
                    churn {client.score_reactivation}%
                  </span>
                </div>

                <div className="mt-2 flex flex-wrap items-center gap-2 text-xs">
                  {client.activite_ailleurs && <ActivityBadge />}
                  {client.rythme_depasse && (
                    <InfoTooltip
                      label="Rythme dépassé"
                      trigger={
                        <Badge tone="danger" className="whitespace-nowrap">
                          rythme
                        </Badge>
                      }
                      align="left"
                    >
                      {rhythmExplanation(client)}
                    </InfoTooltip>
                  )}
                  <span className="text-slate-400">
                    {formatCompactFcfa(client.ca_estime_split)}
                  </span>
                </div>

                <p className="mt-2 text-sm text-slate-500">{client.action}</p>
              </li>
            ))}
          </ul>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[980px] text-sm">
              <thead>
                <tr className="text-xs uppercase tracking-wider text-slate-400">
                  <th className="py-3 pl-5 text-left font-medium">Compte</th>
                  <th className="py-3 pl-3 text-left font-medium">Volume</th>
                  <th className="py-3 pl-3 text-left font-medium">CA estimé</th>
                  <th className="py-3 pl-3 text-left font-medium">Churn</th>
                  <th className="py-3 pl-3 text-left font-medium">Silence</th>
                  <th className="py-3 pl-3 pr-3 text-left font-medium">Priorité</th>
                  <th className="py-3 pl-3 pr-5 text-left font-medium">Action</th>
                </tr>
              </thead>

              <tbody>
                {pagedClients.map((client) => (
                  <tr
                    key={client.organisation}
                    className="border-t border-slate-100 transition-colors hover:bg-slate-50/70"
                  >
                    <td className="py-3 pl-5">
                      <div className="flex items-center gap-3">
                        <Avatar name={client.organisation} size="md" />
                        <div className="min-w-0">
                          <Link
                            to={`/clients/${encodeURIComponent(client.organisation)}`}
                            className="block truncate font-medium text-ink hover:underline"
                          >
                            {client.organisation}
                          </Link>
                          <p className="text-xs text-slate-400">
                            RFM {client.rfm_score}/15 · {client.segment}
                          </p>
                        </div>
                      </div>
                    </td>

                    <td className="whitespace-nowrap py-3 pl-3 tabular-nums text-slate-600">
                      {client.total_jobs} offres · {client.total_tenders} AO
                      <span className="block text-xs text-slate-400">
                        {client.total_interactions} interactions
                      </span>
                    </td>

                    <td className="whitespace-nowrap py-3 pl-3 tabular-nums text-slate-600">
                      {formatCompactFcfa(client.ca_estime_split)}
                    </td>

                    <td className="whitespace-nowrap py-3 pl-3">
                      <span
                        className={`font-semibold tabular-nums ${churnColor(
                          client.score_reactivation,
                        )}`}
                      >
                        {client.score_reactivation}%
                      </span>
                    </td>

                    <td className="whitespace-nowrap py-3 pl-3">
                      <span className="tabular-nums text-slate-600">
                        {client.jours_inactivite} j
                      </span>
                      <span className="ml-2 inline-flex items-center gap-1 align-middle">
                        {client.activite_ailleurs && <ActivityBadge />}
                        {client.rythme_depasse && (
                          <InfoTooltip
                            label="Rythme dépassé"
                            trigger={
                              <Badge tone="danger" className="whitespace-nowrap">
                                rythme
                              </Badge>
                            }
                            align="left"
                          >
                            {rhythmExplanation(client)}
                          </InfoTooltip>
                        )}
                      </span>
                    </td>

                    <td className="whitespace-nowrap py-3 pl-3 pr-3">
                      <Badge tone={priorityTone(client.priorite)} dot>
                        {client.priorite}
                      </Badge>
                    </td>

                    <td className="max-w-[240px] py-3 pl-3 pr-5 text-slate-500">
                      <span className="line-clamp-2">{client.action}</span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {!loading && filteredClients.length > 0 && (
          <div className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-100 px-5 py-3 text-sm text-slate-500">
            <span>
              {filteredClients.length} compte
              {filteredClients.length > 1 ? "s" : ""} · page{" "}
              <b className="text-slate-700">{currentPage + 1}</b> sur{" "}
              {pageCount}
            </span>

            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => setPage(Math.max(0, currentPage - 1))}
                disabled={currentPage === 0}
                className="rounded-lg border border-slate-200 px-3 py-1.5 text-sm font-medium text-slate-600 transition hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-40"
              >
                Précédent
              </button>
              <button
                type="button"
                onClick={() =>
                  setPage(Math.min(pageCount - 1, currentPage + 1))
                }
                disabled={currentPage >= pageCount - 1}
                className="rounded-lg border border-slate-200 px-3 py-1.5 text-sm font-medium text-slate-600 transition hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-40"
              >
                Suivant
              </button>
            </div>
          </div>
        )}
      </Card>
    </MainLayout>
  );
}
