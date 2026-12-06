import type { LucideIcon } from "lucide-react";
import {
  AlertTriangle,
  ArrowRight,
  Building2,
  Clock,
  ShieldOff,
} from "lucide-react";
import { Link } from "react-router-dom";

import InfoTooltip from "../ui/InfoTooltip";
import { formatCompactFcfa } from "./formatters";
import type { RiskSummary } from "./types";

interface RiskSummaryCardsProps {
  summary: RiskSummary | null;
}

const CARD_STYLES = {
  red: "bg-red-50 border-red-200 text-red-700",
  orange: "bg-orange-50 border-orange-200 text-orange-700",
  amber: "bg-amber-50 border-amber-200 text-amber-700",
  slate: "bg-slate-50 border-slate-200 text-slate-700",
} as const;

/** Les part de CA arrivent en flottant : on les écrit à la française. */
function formatPct(value: number): string {
  return `${String(value).replace(".", ",")} %`;
}

export default function RiskSummaryCards({ summary }: RiskSummaryCardsProps) {
  if (!summary) {
    return null;
  }

  // Le silence et la preuve sont séparés : un compte silencieux depuis 12 mois
  // est un candidat à vérifier, pas une fermeture. La carte affiche les
  // candidats et rappelle les fermetures réellement confirmées.
  const cards: {
    title: string;
    value: string | number;
    detail: string;
    hint: string;
    extra?: string;
    link?: string;
    icon: LucideIcon;
    color: keyof typeof CARD_STYLES;
  }[] = [
    {
      title: "Valeur à risque",
      value: formatCompactFcfa(summary.ca_risque),
      detail: `${summary.clients_risque} clients · ${formatPct(summary.part_ca_risque)} du CA`,
      hint: "CA estimé des comptes encore ouverts dont le score RFM est faible (8/15 ou moins). Les comptes fermés sont exclus.",
      icon: AlertTriangle,
      color: "red" as const,
    },
    {
      title: "Grands comptes dormants",
      value: summary.clients_dormants,
      detail: `${formatCompactFcfa(summary.ca_dormant)} · ${formatPct(summary.part_ca_dormant)} du CA`,
      hint: "Comptes à forte valeur (RFM 9/15 ou plus) sans activité depuis 90 jours. Ce sont les oublis les plus coûteux.",
      icon: Building2,
      color: "orange" as const,
    },
    {
      title: "Dormants depuis 6 mois",
      value: summary.dormants_180_plus,
      detail: `sur ${summary.clients_dormants} dormants · ${summary.dormants_90_179} entre 90 et 179 j`,
      hint: "Parmi les grands comptes dormants, ceux dont le silence atteint 180 jours. Plus le silence dure, plus la reconquête est difficile.",
      icon: Clock,
      color: "amber" as const,
    },
    {
      title: "À vérifier (12 mois)",
      value: summary.clients_candidats_fermeture,
      detail: `${formatCompactFcfa(summary.ca_candidat_fermeture)} historiques · encore ouverts`,
      hint: "Comptes sans publication depuis 12 mois et sans activité trouvée ailleurs. C'est un signal de silence, pas une fermeture : ils restent ouverts et relançables jusqu'à une confirmation humaine.",
      extra: `${summary.clients_fermes} fermeture${summary.clients_fermes > 1 ? "s" : ""} confirmée${summary.clients_fermes > 1 ? "s" : ""} · ${formatCompactFcfa(summary.ca_ferme)}`,
      link: "/veille",
      icon: ShieldOff,
      color: "slate" as const,
    },
  ];

  return (
    <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4 mt-8">
      {cards.map((card) => {
        const Icon = card.icon;

        return (
          <div
            key={card.title}
            className={`rounded-2xl border p-5 ${CARD_STYLES[card.color]}`}
          >
            <div className="flex items-center justify-between gap-2">
              <h3 className="font-semibold">
                <InfoTooltip
                  align="left"
                  label={`Comprendre : ${card.title}`}
                  trigger={<span>{card.title}</span>}
                >
                  {card.hint}
                </InfoTooltip>
              </h3>
              <Icon size={20} aria-hidden="true" />
            </div>

            <p className="text-3xl font-bold mt-3 tabular-nums">{card.value}</p>

            <p className="text-sm mt-1 opacity-80">{card.detail}</p>

            {card.extra && (
              <p className="mt-3 border-t border-slate-300 pt-3 text-sm opacity-90">
                {card.extra}
              </p>
            )}

            {card.link && (
              <Link
                to={card.link}
                className="mt-2 inline-flex items-center gap-1 text-sm font-medium underline underline-offset-2 hover:opacity-80"
              >
                Vérifier ces comptes
                <ArrowRight size={14} aria-hidden="true" />
              </Link>
            )}
          </div>
        );
      })}
    </div>
  );
}
