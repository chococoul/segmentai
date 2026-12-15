import { Suspense, lazy } from "react";
import {
  BrowserRouter,
  Navigate,
  Route,
  Routes,
} from "react-router-dom";

import { DEMO_MODE } from "./lib/demo";
import Spinner from "./components/ui/Spinner";

// Les écrans sont chargés à la demande : le premier affichage ne télécharge
// que la page d'accueil (les graphiques Recharts et la table virtualisée
// représentent l'essentiel du bundle).
const Aujourdhui = lazy(() => import("./pages/Aujourdhui"));
const Dashboard = lazy(() => import("./pages/Dashboard"));
const MaquettePilotage = lazy(() => import("./pages/MaquettePilotage"));
const Customers = lazy(() => import("./pages/Customers"));
const Contrats = lazy(() => import("./pages/Contrats"));
const Automations = lazy(() => import("./pages/Automations"));
const Settings = lazy(() => import("./pages/Settings"));
const Analytics = lazy(() => import("./pages/Analytics"));
const Publications = lazy(() => import("./pages/Publications"));
const ReactivationClients = lazy(() => import("./pages/ReactivationClients"));
const ClientDetails = lazy(() => import("./pages/clients/ClientDetails"));
const Verification = lazy(() => import("./pages/Verification"));

function Chargement() {
  return (
    <div
      className="flex min-h-screen items-center justify-center bg-slate-100"
      role="status"
      aria-live="polite"
    >
      <div className="flex flex-col items-center gap-3">
        <Spinner size="lg" label="Chargement de SegmentAI…" />
        <p className="text-sm text-slate-500">Chargement de SegmentAI…</p>
      </div>
    </div>
  );
}

function App() {
  return (
    <BrowserRouter>
      <Suspense fallback={<Chargement />}>
        <Routes>
          <Route path="/" element={<Aujourdhui />} />
          <Route path="/aujourdhui" element={<Navigate to="/" replace />} />
          <Route path="/pilotage" element={<Dashboard />} />
          <Route path="/dashboard" element={<Navigate to="/pilotage" replace />} />
          <Route path="/maquette-pilotage" element={<MaquettePilotage />} />
          <Route path="/customers" element={<Customers />} />
          <Route path="/contrats" element={<Contrats />} />
          <Route path="/publications" element={<Publications />} />
          {/* Legacy path, kept so old links keep working. */}
          <Route path="/segments" element={<Navigate to="/publications" replace />} />
          <Route path="/analytic" element={<Analytics />} />
          {/* n8n n'existe pas sur la démonstration publique : on renvoie
              l'accueil au lieu d'un écran d'erreur. */}
          <Route
            path="/automations"
            element={DEMO_MODE ? <Navigate to="/" replace /> : <Automations />}
          />
          <Route path="/settings" element={<Settings />} />
          <Route path="/reactivation-clients" element={<ReactivationClients />} />
          <Route path="/veille" element={<Verification />} />
          <Route path="/clients/:organisation" element={<ClientDetails />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </Suspense>
    </BrowserRouter>
  );
}

export default App;
