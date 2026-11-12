import type { ReactNode } from "react";
import { formatDate, formatCompactFcfa } from "../risk/formatters";

export interface PortfolioHealthData {
  organisations: number;
  activite: {
    actifs: number;
    a_relancer: number;
    fermes: number;
    actifs_ailleurs: number;
  };
  interactions_fermees: number;
  derniere_activite: string | null;
  prochaine_relance: {
    organisation: string;
    priority: string;
    jours_inactivite: number;
    derniere_activite: string;
    ca_estime: number;
  } | null;
}

type ActivityKey = "actifs" | "a_relancer" | "actifs_ailleurs" | "fermes";

const STATUS_ORDER: ActivityKey[] = [
  "actifs",
  "a_relancer",
  "actifs_ailleurs",
  "fermes",
];

const STATUS_LABEL: Record<ActivityKey, string> = {
  actifs: "Actifs",
  a_relancer: "À relancer",
  actifs_ailleurs: "Actifs ailleurs",
  fermes: "Sans activité 12 mois",
};

const STATUS_HINT: Record<ActivityKey, string> = {
  actifs: "publication il y a moins de 90 jours",
  a_relancer: "silence de 91 à 365 jours",
  actifs_ailleurs: "silence ici, mais une annonce récente ailleurs",
  fermes: "aucune publication depuis 12 mois",
};

const STATUS_BAR: Record<ActivityKey, string> = {
  actifs: "bg-emerald-500",
  a_relancer: "bg-amber-400",
  actifs_ailleurs: "bg-sky-400",
  fermes: "bg-slate-400",
};

const STATUS_DOT: Record<ActivityKey, string> = {
  actifs: "bg-emerald-500",
  a_relancer: "bg-amber-400",
  actifs_ailleurs: "bg-sky-400",
  fermes: "bg-slate-400",
};

/** Seuil de fermeture, aligné sur `client_score.SILENCE_FERMETURE_JOURS`. */
const CLOSED_DAYS = 365;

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
  const { actifs, a_relancer, actifs_ailleurs, fermes } = health.activite;

  const total = actifs + a_relancer + actifs_ailleurs + fermes;
  const ouvert = total - fermes;
  const next = health.prochaine_relance;

  return (
    <section
      className="rounded-3xl border border-slate-200 bg-white p-6 shadow-sm"
      aria-label="Santé du portefeuille"
    >
      <div className="grid gap-8 lg:grid-cols-[1.1fr_1.6fr_1.2fr]">
        {/* Bloc chiffre principal */}
        <Column label="Portefeuille suivi">
          <div className="flex flex-wrap items-baseline gap-2">
            <span className="text-4xl font-bold tabular-nums text-slate-900">
              {health.organisations}
            </span>
            <span className="text-lg text-slate-500">organisations</span>
          </div>

          <p className="text-sm text-slate-600">
            <b className="text-slate-900">{ouvert}</b> encore ouvertes ·{" "}
            <b className="text-slate-900">{fermes}</b> fermées
          </p>

          <p className="text-sm text-slate-600">
            <b className="text-slate-900">{health.interactions_fermees}</b>{" "}
            interactions cumulées chez les comptes fermés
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
          <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
            <span className="text-sm text-slate-600">
              <b className="text-slate-900">{fermes}</b> comptes sans activité
              depuis plus d'un an
            </span>
            <span className="text-sm font-semibold text-slate-600">
              {total > 0 ? Math.round(pct(fermes, total)) : 0} %
            </span>
          </div>

          <div
            className="flex h-2.5 w-full overflow-hidden rounded-full bg-slate-100"
            role="img"
            aria-label={`Actifs ${actifs}, à relancer ${a_relancer}, actifs ailleurs ${actifs_ailleurs}, sans activité 12 mois ${fermes}`}
          >
            {STATUS_ORDER.map((key) => (
              <div
                key={key}
                className={STATUS_BAR[key]}
                style={{ width: `${pct(health.activite[key], total)}%` }}
              />
            ))}
          </div>

          <ul className="flex flex-wrap gap-x-5 gap-y-2">
            {STATUS_ORDER.map((key) => (
              <li
                key={key}
                className="flex items-center gap-2 text-sm text-slate-600"
                title={STATUS_HINT[key]}
              >
                <Dot className={STATUS_DOT[key]} />
                {STATUS_LABEL[key]}{" "}
                <b className="text-slate-900 tabular-nums">
                  {health.activite[key]}
                </b>
              </li>
            ))}
          </ul>

          <p className="text-xs text-slate-400">
            Un compte sans publication depuis 12 mois et sans activité trouvée
            ailleurs est fermé : il ne figure plus dans les relances.
          </p>
        </Column>

        {/* Prochaine action */}
        <Column label="Prochaine relance">
          <div className="rounded-2xl bg-slate-50 p-4">
            {next ? (
              <>
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-semibold text-slate-900">
                    {next.organisation}
                  </span>
                  <span
                    className={`rounded-full px-2 py-0.5 text-xs font-medium ${
                      next.jours_inactivite > CLOSED_DAYS
                        ? "bg-rose-100 text-rose-700"
                        : "bg-amber-100 text-amber-700"
                    }`}
                  >
                    {next.priority} · {next.jours_inactivite} j
                  </span>
                </div>

                <p className="mt-2 text-sm text-slate-600">
                  Dernière activité le {formatDate(next.derniere_activite)} ·{" "}
                  <b className="text-slate-900">
                    {formatCompactFcfa(next.ca_estime)}
                  </b>{" "}
                  de valeur estimée
                </p>
              </>
            ) : (
              <p className="text-sm text-slate-500">
                Aucune relance prioritaire : tout le portefeuille ouvert est
                actif.
              </p>
            )}
          </div>
        </Column>
      </div>
    </section>
  );
}
