import { Link } from "react-router-dom";

import { useCompactLayout } from "../../lib/useCompactLayout";
import { formatDate, formatFcfa } from "./formatters";
import type { DormantAccount } from "./types";

interface DormantAccountsTableProps {
  accounts: DormantAccount[];
  limit?: number;
}

export default function DormantAccountsTable({
  accounts,
  limit = 10,
}: DormantAccountsTableProps) {
  const rows = accounts.slice(0, limit);
  const compact = useCompactLayout();

  return (
    <div className="bg-white rounded-2xl p-6 shadow-sm h-full">
      <div className="flex items-start justify-between gap-4 mb-4">
        <div>
          <h2 className="text-xl font-semibold">🏦 Grands comptes dormants</h2>
          <p className="text-sm text-gray-500 mt-1">
            RFM ≥ 9 et aucune activité depuis au moins 90 jours. Ces comptes
            n'apparaissent pas dans les alertes RFM classiques.
          </p>
        </div>
      </div>

      {rows.length === 0 ? (
        <p className="text-sm text-gray-500 py-8 text-center">
          Aucun grand compte dormant détecté sur la période.
        </p>
      ) : compact ? (
        <ul className="divide-y divide-slate-100">
          {rows.map((row) => (
            <li key={row.organisation} className="py-3 first:pt-0 last:pb-0">
              <div className="flex items-start justify-between gap-3">
                <Link
                  to={`/clients/${encodeURIComponent(row.organisation)}`}
                  className="min-w-0 font-medium text-blue-600 hover:underline"
                >
                  {row.organisation}
                </Link>

                <span className="shrink-0 rounded bg-red-100 px-2 py-0.5 text-xs text-red-700">
                  {Math.round(row.jours_depuis_pub)} j
                </span>
              </div>

              <div className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 text-sm text-slate-600">
                <span>
                  <b className="tabular-nums">{row.total_interactions}</b>{" "}
                  interactions
                </span>
                <span>· {formatDate(row.derniere_activite)}</span>
                <span className="font-semibold">
                  {formatFcfa(row.ca_estime_split)}
                </span>
              </div>
            </li>
          ))}
        </ul>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="text-left text-gray-500 border-b">
                <th className="py-2 pr-4 font-medium">Organisation</th>
                <th className="py-2 pr-4 font-medium text-right">
                  Interactions
                </th>
                <th className="py-2 pr-4 font-medium text-right">Inactif</th>
                <th className="py-2 pr-4 font-medium">Dernière activité</th>
                <th className="py-2 font-medium text-right">CA estimé</th>
              </tr>
            </thead>

            <tbody>
              {rows.map((row) => (
                <tr
                  key={row.organisation}
                  className="border-b last:border-b-0 hover:bg-slate-50"
                >
                  <td className="py-3 pr-4">
                    <Link
                      to={`/clients/${encodeURIComponent(row.organisation)}`}
                      className="text-blue-600 hover:underline font-medium"
                    >
                      {row.organisation}
                    </Link>
                  </td>

                  <td className="py-3 pr-4 text-right">
                    {row.total_interactions}
                  </td>

                  <td className="py-3 pr-4 text-right whitespace-nowrap">
                    <span className="bg-red-100 text-red-700 px-2 py-1 rounded">
                      {Math.round(row.jours_depuis_pub)} j
                    </span>
                  </td>

                  <td className="py-3 pr-4 whitespace-nowrap text-gray-600">
                    {formatDate(row.derniere_activite)}
                  </td>

                  <td className="py-3 text-right font-semibold whitespace-nowrap">
                    {formatFcfa(row.ca_estime_split)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
