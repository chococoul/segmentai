import MainLayout from "../layouts/MainLayout";
import Spinner from "../components/ui/Spinner";
import axios from "axios";
import { useEffect, useState } from "react";
import { apiUrl } from "../lib/api";

interface AppConfig {
  database: { host: string; port: number; name: string } | null;
  n8n: { base_url: string; configured: boolean };
  segmentation: {
    premium_min_publications: number;
    active_min_publications: number;
  };
  write_protection_enabled: boolean;
}

function Row({ label, value }: { label: string; value: React.ReactNode }) {
  return (
    <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1 border-t border-slate-100 py-3 first:border-t-0 first:pt-0">
      <span className="text-slate-600">{label}</span>
      <span className="min-w-0 break-words text-right font-medium text-slate-900">
        {value}
      </span>
    </div>
  );
}

function Card({
  title,
  children,
}: {
  title: string;
  children: React.ReactNode;
}) {
  return (
    <div className="bg-white p-6 rounded-xl shadow-sm">
      <h2 className="text-xl font-semibold mb-4">{title}</h2>
      {children}
    </div>
  );
}

function Status({ ok, label }: { ok: boolean; label: string }) {
  return (
    <span
      className={`px-3 py-1 rounded-full text-sm ${
        ok ? "bg-green-100 text-green-700" : "bg-red-100 text-red-700"
      }`}
    >
      {label}
    </span>
  );
}

export default function Settings() {
  const [config, setConfig] = useState<AppConfig | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    axios
      .get<AppConfig>(apiUrl("/api/config"))
      .then((response) => setConfig(response.data))
      .catch((err) => {
        console.error(err);
        setError("Impossible de charger la configuration du serveur.");
      });
  }, []);

  return (
    <MainLayout>
      <h1 className="mb-2 text-3xl font-bold sm:text-4xl">Paramètres</h1>

      <p className="text-slate-500 mb-6">
        Configuration effective du serveur, en lecture seule. Ces valeurs
        proviennent de <code>backend/.env</code> et ne se modifient pas depuis
        l'interface.
      </p>

      {error && (
        <div className="bg-red-50 border border-red-200 text-red-700 rounded-xl p-4 mb-6">
          {error}
        </div>
      )}

      {!config && !error && (
        <div className="flex items-center gap-3 text-slate-500">
          <Spinner size="sm" decorative />
          Chargement de la configuration…
        </div>
      )}

      {config && (
        <div className="grid gap-6">
          <Card title="Base de données">
            {config.database ? (
              <>
                <Row label="Hôte" value={config.database.host} />
                <Row label="Port" value={config.database.port} />
                <Row label="Base" value={config.database.name} />
              </>
            ) : (
              <p className="text-slate-500">
                Connexion non configurée (DATABASE_URL absente).
              </p>
            )}
          </Card>

          <Card title="Automatisation n8n">
            <Row label="Instance" value={config.n8n.base_url} />
            <Row
              label="Clé API"
              value={
                <Status
                  ok={config.n8n.configured}
                  label={config.n8n.configured ? "Configurée" : "Absente"}
                />
              }
            />
          </Card>

          <Card title="Segmentation">
            <Row
              label="Seuil Premium"
              value={`${config.segmentation.premium_min_publications} publications et plus`}
            />
            <Row
              label="Seuil Actif"
              value={`${config.segmentation.active_min_publications} à ${
                config.segmentation.premium_min_publications - 1
              } publications`}
            />
          </Card>

          <Card title="Sécurité">
            <Row
              label="Protection des écritures"
              value={
                <Status
                  ok={config.write_protection_enabled}
                  label={
                    config.write_protection_enabled ? "Active" : "Désactivée"
                  }
                />
              }
            />
            <p className="text-sm text-slate-500 mt-4">
              Les requêtes d'écriture exigent l'en-tête <code>X-API-Key</code>.
              La clé est répartie via <code>VITE_WRITE_API_KEY</code> et n'est
              donc pas un secret côté navigateur.
            </p>
          </Card>
        </div>
      )}
    </MainLayout>
  );
}
