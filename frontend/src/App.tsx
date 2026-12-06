import {
  BrowserRouter,
  Navigate,
  Route,
  Routes,
} from "react-router-dom";

import Dashboard from "./pages/Dashboard";
import Aujourdhui from "./pages/Aujourdhui";
import MaquettePilotage from "./pages/MaquettePilotage";
import Customers from "./pages/Customers";
import Contrats from "./pages/Contrats";
import Automations from "./pages/Automations";
import Settings from "./pages/Settings";
import Analytics from "./pages/Analytics";
import Publications from "./pages/Publications";
import ReactivationClients from "./pages/ReactivationClients";
import ClientDetails from "./pages/clients/ClientDetails";
import Verification from "./pages/Verification";

function App() {
  return (
    <BrowserRouter>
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
        <Route path="/automations" element={<Automations />} />
        <Route path="/settings" element={<Settings />} />
        <Route path="/reactivation-clients" element={<ReactivationClients />} />
        <Route path="/veille" element={<Verification />} />
        <Route path="/clients/:organisation" element={<ClientDetails />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </BrowserRouter>
  );
}

export default App;
