import { Suspense, lazy, useEffect, useState } from "react";
import type { ReactElement } from "react";
import {
  BrowserRouter,
  Navigate,
  Route,
  Routes,
} from "react-router-dom";

import { DEMO_MODE } from "./lib/demo";
import Spinner from "./components/ui/Spinner";
import { clearSession, fetchAuthStatus, fetchMe, getStoredUser } from "./lib/auth";
import type { AuthUser } from "./lib/auth";
import Login from "./pages/Login";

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

function RequireAuth({
  authDisabled,
  user,
  children,
}: {
  authDisabled: boolean;
  user: AuthUser | null;
  children: ReactElement;
}) {
  if (authDisabled) return children;
  if (!user) return <Navigate to="/login" replace />;
  return children;
}

function App() {
  const [ready, setReady] = useState(false);
  const [authDisabled, setAuthDisabled] = useState(true);
  const [user, setUser] = useState<AuthUser | null>(getStoredUser());

  useEffect(() => {
    let mounted = true;
    (async () => {
      try {
        const status = await fetchAuthStatus();
        if (!mounted) return;
        setAuthDisabled(status.auth_disabled);
        if (!status.auth_disabled) {
          const me = await fetchMe();
          if (!mounted) return;
          if (me) setUser(me);
          else {
            clearSession();
            setUser(null);
          }
        }
      } catch {
        // En cas d'erreur réseau, on ne bloque pas la démo.
        if (mounted) setAuthDisabled(true);
      } finally {
        if (mounted) setReady(true);
      }
    })();
    return () => {
      mounted = false;
    };
  }, []);

  if (!ready) return <Chargement />;

  return (
    <BrowserRouter>
      <Suspense fallback={<Chargement />}>
        <Routes>
          <Route
            path="/login"
            element={<Login authDisabled={authDisabled} user={user} onLogin={setUser} />}
          />

          <Route path="/" element={<RequireAuth authDisabled={authDisabled} user={user}><Aujourdhui /></RequireAuth>} />
          <Route path="/aujourdhui" element={<Navigate to="/" replace />} />
          <Route path="/pilotage" element={<RequireAuth authDisabled={authDisabled} user={user}><Dashboard /></RequireAuth>} />
          <Route path="/dashboard" element={<Navigate to="/pilotage" replace />} />
          <Route path="/maquette-pilotage" element={<RequireAuth authDisabled={authDisabled} user={user}><MaquettePilotage /></RequireAuth>} />
          <Route path="/customers" element={<RequireAuth authDisabled={authDisabled} user={user}><Customers /></RequireAuth>} />
          <Route path="/contrats" element={<RequireAuth authDisabled={authDisabled} user={user}><Contrats /></RequireAuth>} />
          <Route path="/publications" element={<RequireAuth authDisabled={authDisabled} user={user}><Publications /></RequireAuth>} />
          {/* Legacy path, kept so old links keep working. */}
          <Route path="/segments" element={<Navigate to="/publications" replace />} />
          <Route path="/analytic" element={<RequireAuth authDisabled={authDisabled} user={user}><Analytics /></RequireAuth>} />
          {/* n8n n'existe pas sur la démonstration publique : on renvoie
              l'accueil au lieu d'un écran d'erreur. */}
          <Route
            path="/automations"
            element={DEMO_MODE ? <Navigate to="/" replace /> : <RequireAuth authDisabled={authDisabled} user={user}><Automations /></RequireAuth>}
          />
          <Route path="/settings" element={<RequireAuth authDisabled={authDisabled} user={user}><Settings /></RequireAuth>} />
          <Route path="/reactivation-clients" element={<RequireAuth authDisabled={authDisabled} user={user}><ReactivationClients /></RequireAuth>} />
          <Route path="/veille" element={<RequireAuth authDisabled={authDisabled} user={user}><Verification /></RequireAuth>} />
          <Route path="/clients/:organisation" element={<RequireAuth authDisabled={authDisabled} user={user}><ClientDetails /></RequireAuth>} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </Suspense>
    </BrowserRouter>
  );
}

export default App;
