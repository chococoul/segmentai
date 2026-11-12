import MainLayout from "../layouts/MainLayout";

import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
} from "recharts";
import axios from "axios";
import { useEffect, useState } from "react";
import { apiUrl } from "../lib/api";

interface Secteur {
  secteur: string;
  total: number;
}

interface Ville {
  ville: string;
  total: number;
}


export default function Automations() {
  const [secteurData, setSecteurData] =
  useState<Secteur[]>([]);

  const [villeData, setVilleData] = useState<Ville[]>([]);
  
  useEffect(() => {
  axios
    .get(apiUrl("/api/secteurs"))
    .then((response) => {
      setSecteurData(response.data);
    });

  axios
    .get(apiUrl("/api/villes"))
    .then((response) => {
      setVilleData(response.data);
    });

}, []);
  return (
    <MainLayout>
      <h1 className="text-4xl font-bold mb-2">
        Analytique
      </h1>

      <p className="text-slate-500 mb-6">
        Analyse des secteurs et des zones géographiques.
      </p>

      <div className="grid grid-cols-1 xl:grid-cols-2 gap-6">

        <div className="bg-white p-6 rounded-xl shadow-sm">
          <h2 className="text-xl font-semibold mb-4">
            Publications par secteur
          </h2>

          <div className="h-80">
            <ResponsiveContainer>
              <BarChart data={secteurData}>
                <CartesianGrid strokeDasharray="3 3" />
                <XAxis dataKey="secteur" />
                <YAxis />
                <Tooltip />
                <Bar
                  dataKey="total"
                  fill="#2563eb"
                  radius={[8, 8, 0, 0]}
                />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="bg-white p-6 rounded-xl shadow-sm">
          <h2 className="text-xl font-semibold mb-4">
            Publications par ville
          </h2>

          <div className="h-80">
            <ResponsiveContainer>
              <BarChart data={villeData}>
                <CartesianGrid strokeDasharray="3 3" />
                <XAxis dataKey="ville" />
                <YAxis />
                <Tooltip />
                <Bar
                  dataKey="total"
                  fill="#10b981"
                  radius={[8, 8, 0, 0]}
                />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

      </div>
    </MainLayout>
  );
}