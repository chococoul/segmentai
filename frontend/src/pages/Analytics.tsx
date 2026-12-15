import MainLayout from "../layouts/MainLayout";
import Spinner from "../components/ui/Spinner";

import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  Legend,
} from "recharts";
import axios from "axios";
import { useEffect, useState } from "react";
import { apiUrl } from "../lib/api";
import { useCompactLayout } from "../lib/useCompactLayout";

interface Secteur {
  secteur: string;
  total: number;
  offres_emploi: number;
  appels_offre: number;
}

interface Ville {
  ville: string;
  total: number;
  offres_emploi: number;
  appels_offre: number;
}

/**
 * Sur téléphone, quinze libellés de secteurs ne tiennent pas sous un
 * graphique : ils se chevauchent et deviennent illisibles. On affiche alors un
 * classement en barres, qui porte la même information.
 */
function RankedList({
  rows,
  label,
  max,
  color,
}: {
  rows: { name: string; total: number; detail?: string }[];
  label: string;
  max: number;
  color: string;
}) {
  if (rows.length === 0) {
    return <p className="text-sm text-slate-500">Aucune donnée.</p>;
  }

  return (
    <ul className="space-y-3">
      {rows.map((row) => (
        <li key={row.name}>
          <div className="flex items-baseline justify-between gap-3">
            <span className="min-w-0 break-words text-sm text-slate-700">
              {row.name}
            </span>
            <span className="shrink-0 text-sm font-semibold tabular-nums text-slate-900">
              {row.total}
            </span>
          </div>
          {row.detail && (
            <p className="text-xs text-slate-400">{row.detail}</p>
          )}
          <div
            className="mt-1 h-1.5 w-full overflow-hidden rounded-full bg-slate-100"
            role="img"
            aria-label={`${label} : ${row.name}, ${row.total}`}
          >
            <div
              className={`h-full rounded-full ${color}`}
              style={{ width: `${Math.max(2, (row.total / max) * 100)}%` }}
            />
          </div>
        </li>
      ))}
    </ul>
  );
}

export default function Analytics() {
  const [secteurData, setSecteurData] = useState<Secteur[]>([]);
  const [villeData, setVilleData] = useState<Ville[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const compact = useCompactLayout();

  const loadData = async () => {
    setLoading(true);
    setError(null);

    const [secteursRes, villesRes] = await Promise.allSettled([
      axios.get<Secteur[]>(apiUrl("/api/secteurs")),
      axios.get<Ville[]>(apiUrl("/api/villes")),
    ]);

    if (secteursRes.status === "fulfilled") {
      setSecteurData(secteursRes.value.data);
    }
    if (villesRes.status === "fulfilled") {
      setVilleData(villesRes.value.data);
    }

    if (secteursRes.status === "rejected" || villesRes.status === "rejected") {
      setError("Impossible de charger les données d'analyse.");
    }

    setLoading(false);
  };

  useEffect(() => {
    loadData();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const secteurs = [...secteurData]
    .sort((a, b) => b.total - a.total)
    .slice(0, compact ? 10 : secteurData.length);

  const villes = [...villeData]
    .sort((a, b) => b.total - a.total)
    .slice(0, compact ? 10 : villeData.length);

  const maxSecteur = Math.max(...secteurs.map((row) => row.total), 1);
  const maxVille = Math.max(...villes.map((row) => row.total), 1);

  return (
    <MainLayout>
      <h1 className="text-3xl sm:text-4xl font-bold mb-2">Analytique</h1>

      <p className="text-slate-500 mb-6">
        Analyse des secteurs et des zones géographiques.
      </p>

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

      {loading && !error && (
        <div className="mb-6 flex items-center gap-3 rounded-2xl border border-slate-200 bg-white px-5 py-4 text-sm text-slate-500">
          <Spinner size="sm" decorative />
          Chargement des analyses…
        </div>
      )}

      <div className="grid grid-cols-1 xl:grid-cols-2 gap-6">
        <div className="bg-white p-4 sm:p-6 rounded-xl shadow-sm">
          <h2 className="text-xl font-semibold mb-4">
            Publications par secteur
          </h2>

          {compact ? (
            <RankedList
              rows={secteurs.map((row) => ({
                name: row.secteur,
                total: row.total,
                detail: `${row.offres_emploi} offres · ${row.appels_offre} appels`,
              }))}
              label="Secteur"
              max={maxSecteur}
              color="bg-blue-500"
            />
          ) : (
            <div className="h-80">
              <ResponsiveContainer>
                <BarChart data={secteurs}>
                  <CartesianGrid strokeDasharray="3 3" />
                  <XAxis dataKey="secteur" tick={{ fontSize: 11 }} />
                  <YAxis />
                  <Tooltip />
                  <Legend />
                  <Bar
                    dataKey="offres_emploi"
                    name="Offres d'emploi"
                    stackId="a"
                    fill="#2563eb"
                  />
                  <Bar
                    dataKey="appels_offre"
                    name="Appels d'offres"
                    stackId="a"
                    fill="#93c5fd"
                    radius={[8, 8, 0, 0]}
                  />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>

        <div className="bg-white p-4 sm:p-6 rounded-xl shadow-sm">
          <h2 className="text-xl font-semibold mb-4">
            Publications par ville
          </h2>

          {compact ? (
            <RankedList
              rows={villes.map((row) => ({
                name: row.ville || "Ville inconnue",
                total: row.total,
                detail: `${row.offres_emploi} offres · ${row.appels_offre} appels`,
              }))}
              label="Ville"
              max={maxVille}
              color="bg-emerald-500"
            />
          ) : (
            <div className="h-80">
              <ResponsiveContainer>
                <BarChart data={villes}>
                  <CartesianGrid strokeDasharray="3 3" />
                  <XAxis dataKey="ville" tick={{ fontSize: 11 }} />
                  <YAxis />
                  <Tooltip />
                  <Legend />
                  <Bar
                    dataKey="offres_emploi"
                    name="Offres d'emploi"
                    stackId="a"
                    fill="#10b981"
                  />
                  <Bar
                    dataKey="appels_offre"
                    name="Appels d'offres"
                    stackId="a"
                    fill="#6ee7b7"
                    radius={[8, 8, 0, 0]}
                  />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>
      </div>
    </MainLayout>
  );
}
