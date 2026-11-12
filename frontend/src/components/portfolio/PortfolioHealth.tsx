import type { ReactNode } from "react";
import { formatDate } from "../risk/formatters";

export interface PortfolioHealthData {
  organisations: number;
  activite: {
    actifs: number;
    a_relancer: number;
    dormants: number;
  };
  interactions_dormantes: number;
  derniere_activite: string | null;
  prochaine_relance: {
    organisation: string;
    score_reactivation: number;
    jours_inactivite: number;
    derniere_activite: string;
  } | null;
}

type ActivityKey = "actifs" | "a_relancer" | "dormants";

const STATUS_ORDER: ActivityKey[] = ["actifs", "a_relancer", "dormants"];

const STATUS_LABEL: Record<ActivityKey, string> = {
  actifs: "Actifs",
  a_relancer: "À relancer",
  dormants: "Dormants",
};

const STATUS_BAR: Record<ActivityKey, string> = {
  actifs: "bg-emerald-500",
  a_relancer: "bg-amber-400",
  dormants: "bg-rose-500",
};

const STATUS_DOT: Record<ActivityKey, string> = {
  actifs: "bg-emerald-500",
  a_relancer: "bg-amber-400",
  dormants: "bg-rose-500",
};

/** Seuil de récence, aligné sur `/api/portfolio-health` et `client_recovery`. */
const DORMANT_DAYS = 365;

function pct(value: number, total: number): number {
  return total > 0 ? (value / total) * 100 : 0;
}

function Column({
  label,
  children,
}: {
  label: string;
  children: ReactNode;
}) {
  return (
    <div className="flex flex-col gap-3">
      <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">
        {label}
      </p>
      {children}
    </div>
  );
}

function Dot({ className }: { className: string }) {
  return (
    <span
      aria-hidden="true"
      className={`inline-block h-2 w-2 shrink-0 rounded-full ${className}`}
    />
  );
}

export default function PortfolioHealth({
  health,
}: {
  health: PortfolioHealthData;
}) {
  const total =
    health.activite.actifs +
    health.activite.a_relancer +
    health.activite.dormants;

  const dormantShare = total > 0 ? Math.round(pct(health.activite.dormants, total)) : 0;
  const next = health.prochaine_relance;

  return (
    <section
      className="rounded-3xl border border-slate-200 bg-white p-6 shadow-sm"
      aria-label="Santé du portefeuille"
    >
      <div className="grid gap-8 md:grid-cols-[1.1fr_1.6fr_1.2fr]">
        {/* Bloc chiffre principal */}
        <Column label="Portefeuille suivi">
          <div className="flex items-baseline gap-2">
            <span className="text-4xl font-bold tabular-nums text-slate-900">
              {health.organisations}
            </span>
            <span className="text-lg text-slate-500">organisations</span>
          </div>

          <p className="text-sm text-slate-600">
            <b className="text-slate-900">{health.interactions_dormantes}</b>{" "}
            interactions cumulées chez les dormants
          </p>

          <p className="text-sm text-slate-500">
            Activité la plus récente :{" "}
            <span className="text-slate-700">
              {formatDate(health.derniere_activite)}
            </span>
          </p>

          <p className="text-xs text-slate-400">
            Historique complet des organisations, pas seulement le flux de
            publications en cours.
          </p>
        </Column>

        {/* Jauge de répartition */}
        <Column label="Répartition par récence">
          <div className="flex items-baseline justify-between gap-4">
            <span className="text-sm text-slate-600">
              <b className="text-slate-900">{health.activite.dormants}</b>{" "}
              comptes sans activité depuis plus d'un an
            </span>
            <span className="text-sm font-semibold text-rose-600">
              {dormantShare} %
            </span>
          </div>

          <div
            className="flex h-2.5 w-full overflow-hidden rounded-full bg-slate-100"
            role="img"
            aria-label={`Actifs ${health.activite.actifs}, à relancer ${health.activite.a_relancer}, dormants ${health.activite.dormants}`}
          >
            {STATUS_ORDER.map((key) => (
              <div
                key={key}
                className={STATUS_BAR[key]}
                style={{ width: `${pct(health.activite[key], total)}%` }}
              />
            ))}
          </div>

          <div className="flex flex-wrap gap-x-5 gap-y-2">
            {STATUS_ORDER.map((key) => (
              <span
                key={key}
                className="flex items-center gap-2 text-sm text-slate-600"
              >
                <Dot className={STATUS_DOT[key]} />
                {STATUS_LABEL[key]}{" "}
                <b className="text-slate-900">{health.activite[key]}</b>
              </span>
            ))}
          </div>
        </Column>

        {/* Prochaine action */}
        <Column label="Prochaine relance">
          <div className="rounded-2xl bg-slate-50 p-4">
            {next ? (
              <>
                <div className="flex items-center justify-between gap-2">
                  <span className="font-semibold text-slate-900">
                    {next.organisation}
                  </span>
                  <span
                    className={`rounded-full px-2 py-0.5 text-xs font-medium ${
                      next.jours_inactivite > DORMANT_DAYS
                        ? "bg-rose-100 text-rose-700"
                        : "bg-amber-100 text-amber-700"
                    }`}
                  >
                    {next.jours_inactivite} j
                  </span>
                </div>

                <p className="mt-2 text-sm text-slate-600">
                  Score de réactivation{" "}
                  <b className="text-slate-900">
                    {Math.round(next.score_reactivation)}
                  </b>{" "}
                  · dernière activité le {formatDate(next.derniere_activite)}
                </p>
              </>
            ) : (
              <p className="text-sm text-slate-500">
                Aucune relance prioritaire : tout le portefeuille est actif.
              </p>
            )}
          </div>
        </Column>
      </div>
    </section>
  );
}
