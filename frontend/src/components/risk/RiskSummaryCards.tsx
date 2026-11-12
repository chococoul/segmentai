import {
  AlertTriangle,
  Building2,
  Clock,
  ShieldOff,
} from "lucide-react";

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

export default function RiskSummaryCards({ summary }: RiskSummaryCardsProps) {
  if (!summary) {
    return null;
  }

  const cards = [
    {
      title: "Valeur à risque",
      value: formatCompactFcfa(summary.ca_risque),
      detail: `${summary.clients_risque} clients · ${summary.part_ca_risque} % du CA`,
      icon: AlertTriangle,
      color: "red" as const,
    },
    {
      title: "Grands comptes dormants",
      value: summary.clients_dormants,
      detail: `${formatCompactFcfa(summary.ca_dormant)} · ${summary.part_ca_dormant} % du CA`,
      icon: Building2,
      color: "orange" as const,
    },
    {
      title: "Attrition installée",
      value: summary.dormants_180_plus,
      detail: `dont ${summary.dormants_90_179} en décrochage récent`,
      icon: Clock,
      color: "amber" as const,
    },
    {
      title: "Pertes structurelles",
      value: summary.clients_perdus,
      detail: `${formatCompactFcfa(summary.ca_perdu)} sortis du pipeline`,
      icon: ShieldOff,
      color: "slate" as const,
    },
  ];

  return (
    <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-4 gap-4 mt-8">
      {cards.map((card) => {
        const Icon = card.icon;

        return (
          <div
            key={card.title}
            className={`rounded-2xl border p-5 ${CARD_STYLES[card.color]}`}
          >
            <div className="flex items-center justify-between">
              <h3 className="font-semibold">{card.title}</h3>
              <Icon size={20} />
            </div>

            <p className="text-3xl font-bold mt-3">{card.value}</p>

            <p className="text-sm mt-1 opacity-80">{card.detail}</p>
          </div>
        );
      })}
    </div>
  );
}
