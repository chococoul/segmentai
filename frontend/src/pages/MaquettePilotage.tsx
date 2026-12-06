import MainLayout from "../layouts/MainLayout";
import {
  Area,
  AreaChart,
  ResponsiveContainer,
} from "recharts";
import { ArrowRight, Search, Sparkles } from "lucide-react";
import Avatar from "../components/ui/Avatar";
import Badge from "../components/ui/Badge";
import type { BadgeTone } from "../components/ui/Badge";
import Card from "../components/ui/Card";

/*
 * MAQUETTE — direction « Tracker » pour l'écran Pilotage.
 *
 * Données d'illustration (aucun appel API) : on juge ici la MISE EN PAGE et
 * l'identité (indigo + rail d'état + table comme produit), pas les chiffres.
 */

type State = "danger" | "warning" | "success" | "info";

const STATE: Record<
  State,
  { rail: string; tone: BadgeTone; spark: string }
> = {
  danger: { rail: "bg-danger", tone: "danger", spark: "#e85347" },
  warning: { rail: "bg-warning", tone: "warning", spark: "#f4bd0e" },
  success: { rail: "bg-success", tone: "success", spark: "#1ee0ac" },
  info: { rail: "bg-info", tone: "info", spark: "#09c2de" },
};

interface TrackerRow {
  org: string;
  rfm: number;
  pubs: number;
  state: State;
  label: string;
  days: number;
  spark: number[];
}

const ROWS: TrackerRow[] = [
  {
    org: "Save the Children",
    rfm: 12,
    pubs: 943,
    state: "danger",
    label: "Dormant 180 j",
    days: 214,
    spark: [3, 4, 6, 8, 7, 5, 4, 3, 2, 1, 0, 0],
  },
  {
    org: "UMO Mali",
    rfm: 9,
    pubs: 526,
    state: "warning",
    label: "À relancer",
    days: 112,
    spark: [5, 6, 5, 7, 6, 5, 4, 4, 3, 2, 1, 1],
  },
  {
    org: "SAER EMPLOI",
    rfm: 8,
    pubs: 792,
    state: "warning",
    label: "À surveiller",
    days: 87,
    spark: [6, 7, 6, 8, 7, 6, 5, 5, 4, 3, 2, 2],
  },
  {
    org: "International Rescue Committee",
    rfm: 11,
    pubs: 384,
    state: "success",
    label: "Actif",
    days: 45,
    spark: [4, 5, 6, 7, 8, 9, 8, 9, 10, 9, 10, 11],
  },
  {
    org: "Fekola SA",
    rfm: 7,
    pubs: 338,
    state: "success",
    label: "Actif",
    days: 21,
    spark: [3, 4, 4, 5, 6, 6, 7, 7, 8, 8, 9, 9],
  },
  {
    org: "Embassy of the United States",
    rfm: 6,
    pubs: 248,
    state: "info",
    label: "Suivi",
    days: 60,
    spark: [4, 4, 5, 4, 5, 4, 5, 4, 5, 4, 5, 5],
  },
  {
    org: "Lithium du Mali SA",
    rfm: 10,
    pubs: 375,
    state: "success",
    label: "Actif",
    days: 12,
    spark: [2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13],
  },
  {
    org: "Conseil Norvégien pour les Réfugiés",
    rfm: 8,
    pubs: 352,
    state: "warning",
    label: "À surveiller",
    days: 95,
    spark: [5, 6, 5, 5, 4, 4, 3, 3, 2, 2, 1, 1],
  },
];

const PULSE = [
  { m: "Jan", v: 90 },
  { m: "Fév", v: 120 },
  { m: "Mar", v: 140 },
  { m: "Avr", v: 130 },
  { m: "Mai", v: 160 },
  { m: "Juin", v: 150 },
  { m: "Juil", v: 180 },
  { m: "Aoû", v: 170 },
  { m: "Sep", v: 200 },
  { m: "Oct", v: 190 },
  { m: "Nov", v: 220 },
  { m: "Déc", v: 240 },
];

/** Mini-courbe SVG : une ligne par compte, sans dépendance recharts. */
function Sparkline({
  values,
  color,
  width = 96,
  height = 28,
}: {
  values: number[];
  color: string;
  width?: number;
  height?: number;
}) {
  const max = Math.max(...values);
  const min = Math.min(...values);
  const range = max - min || 1;
  const points = values
    .map((value, index) => {
      const x = (index / (values.length - 1)) * width;
      const y = height - ((value - min) / range) * (height - 3) - 1.5;
      return `${x.toFixed(1)},${y.toFixed(1)}`;
    })
    .join(" ");

  return (
    <svg
      width={width}
      height={height}
      viewBox={`0 0 ${width} ${height}`}
      aria-hidden="true"
      className="overflow-visible"
    >
      <polyline
        points={points}
        fill="none"
        stroke={color}
        strokeWidth="1.75"
        strokeLinecap="round"
        strokeLinejoin="round"
        opacity="0.9"
      />
    </svg>
  );
}

export default function MaquettePilotage() {
  return (
    <MainLayout>
      {/* HÉRO — un seul chiffre + résumé IA + le pouls du portefeuille. */}
      <section className="relative overflow-hidden rounded-3xl bg-gradient-to-br from-accent-dark via-ink to-darker p-8 text-white sm:p-10">
        <div className="flex flex-wrap items-start justify-between gap-8">
          <div>
            <p className="text-xs font-semibold uppercase tracking-[0.2em] text-accent-200">
              Portefeuille suivi
            </p>

            <div className="mt-3 flex items-baseline gap-3">
              <span className="font-display text-7xl font-bold leading-none tracking-tight">
                671
              </span>
              <span className="text-xl text-accent-100">organisations</span>
            </div>

            <p className="mt-4 text-sm text-slate-300">
              1 828 500 publications · 18 285 fiches uniques
            </p>
          </div>

          <div className="max-w-sm rounded-2xl bg-white/10 p-5 ring-1 ring-white/15 backdrop-blur">
            <p className="flex items-center gap-2 text-sm font-semibold text-accent-200">
              <Sparkles size={16} aria-hidden="true" />
              Résumé du jour
            </p>

            <p className="mt-2 text-sm leading-6 text-slate-200">
              3 grands comptes sont muets depuis plus de 90 jours et
              concentrent 32 % du CA estimé. Relancer{" "}
              <b className="text-white">Save the Children</b> d'abord.
            </p>

            <button
              type="button"
              className="mt-3 inline-flex items-center gap-1 text-sm font-medium text-accent-200 transition hover:text-white"
            >
              Voir les actions
              <ArrowRight size={14} aria-hidden="true" />
            </button>
          </div>
        </div>

        {/* Le pouls : une seule rivière d'activité, fine, pleine largeur. */}
        <div className="mt-8 h-16">
          <ResponsiveContainer width="100%" height="100%">
            <AreaChart
              data={PULSE}
              margin={{ top: 0, right: 0, left: 0, bottom: 0 }}
            >
              <defs>
                <linearGradient id="pulseFill" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="0%" stopColor="#6576ff" stopOpacity={0.4} />
                  <stop offset="100%" stopColor="#6576ff" stopOpacity={0} />
                </linearGradient>
              </defs>
              <Area
                type="monotone"
                dataKey="v"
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
              8
            </span>
          </span>
        }
        action={
          <span className="inline-flex items-center gap-1 text-sm text-slate-400">
            <Search size={15} aria-hidden="true" />
            Filtrer
          </span>
        }
        flush
      >
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="text-xs uppercase tracking-wider text-slate-400">
                <th className="w-3" />
                <th className="py-3 pl-4 text-left font-medium">Compte</th>
                <th className="py-3 pl-2 text-left font-medium">
                  Activité 12 mois
                </th>
                <th className="py-3 pr-2 text-right font-medium">Pubs</th>
                <th className="py-3 pl-2 text-left font-medium">État</th>
                <th className="py-3 pr-4 text-right font-medium">Silence</th>
              </tr>
            </thead>

            <tbody>
              {ROWS.map((row) => {
                const state = STATE[row.state];

                return (
                  <tr
                    key={row.org}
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
                        <Avatar name={row.org} size="md" />
                        <div className="min-w-0">
                          <p className="truncate font-medium text-ink">
                            {row.org}
                          </p>
                          <p className="text-xs text-slate-400">
                            RFM {row.rfm}/15
                          </p>
                        </div>
                      </div>
                    </td>

                    <td className="py-3 pl-2">
                      <Sparkline values={row.spark} color={state.spark} />
                    </td>

                    <td className="py-3 pr-2 text-right font-semibold tabular-nums">
                      {row.pubs}
                    </td>

                    <td className="py-3 pl-2">
                      <Badge tone={state.tone} dot>
                        {row.label}
                      </Badge>
                    </td>

                    <td className="py-3 pr-4 text-right text-slate-500 tabular-nums">
                      {row.days} j
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </Card>

      <p className="mt-6 text-xs text-slate-400">
        Maquette — données d'illustration. Un seul graphe, une table, un
        chiffre : la couleur ne dit que l'état.
      </p>
    </MainLayout>
  );
}
