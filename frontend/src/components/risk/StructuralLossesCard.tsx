import { ShieldOff } from "lucide-react";

import { formatDate, formatFcfa } from "./formatters";
import type { StructuralLoss } from "./types";

interface StructuralLossesCardProps {
  losses: StructuralLoss[];
  limit?: number;
}

export default function StructuralLossesCard({
  losses,
  limit = 5,
}: StructuralLossesCardProps) {
  const rows = losses.slice(0, limit);
  const total = losses.reduce((sum, loss) => sum + loss.ca_estime, 0);

  return (
    <div className="bg-white rounded-2xl p-6 shadow-sm h-full">
      <div className="flex items-center gap-2 mb-1">
        <ShieldOff size={18} className="text-slate-500" />

        <h2 className="text-xl font-semibold">Pertes structurelles</h2>
      </div>

      <p className="text-sm text-gray-500 mb-4">
        Comptes clos volontairement : ils ne doivent plus être relancés.
      </p>

      <p className="text-3xl font-bold">{formatFcfa(total)}</p>

      <p className="text-sm text-gray-500 mb-4">
        {losses.length} organisation{losses.length > 1 ? "s" : ""} sortie
        {losses.length > 1 ? "s" : ""} du pipeline
      </p>

      {rows.length === 0 ? (
        <p className="text-sm text-gray-500 py-4">
          Aucune perte documentée. Déclarez une perte depuis la fiche client
          pour la retirer des relances.
        </p>
      ) : (
        <ul className="space-y-3">
          {rows.map((loss) => (
            <li key={loss.id} className="border-t pt-3 first:border-t-0 first:pt-0">
              <p className="font-medium">{loss.organisation}</p>

              <p className="text-sm text-gray-500">
                {formatDate(loss.loss_date)} · {loss.reason}
              </p>

              <p className="text-sm font-semibold mt-1">
                {formatFcfa(loss.ca_estime)}
              </p>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
