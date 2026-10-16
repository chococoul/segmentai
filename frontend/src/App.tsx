import { BrowserRouter, Routes, Route } from "react-router-dom";

import Dashboard from "./pages/Dashboard";
import Customers from "./pages/Customers";
import Automations from "./pages/Automations";
import Settings from "./pages/Settings";
import Analytics from "./pages/Analytics";
import Publications from "./pages/Publications";
import ReactivationClients from "./pages/ReactivationClients";
import ClientDetails from "./pages/clients/ClientDetails";

function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<Dashboard />} />
        <Route path="/customers" element={<Customers />} />
        <Route path="/segments" element={<Publications />} />
        <Route path="/analytic" element={<Analytics />} />
        <Route path="/automations" element={<Automations />} />
        <Route path="/settings" element={<Settings />} />
        <Route path="/reactivation-clients" element={<ReactivationClients />} />
        <Route  path="/clients/:organisation"  element={<ClientDetails />}
/>
      </Routes>
    </BrowserRouter>
  );
}

export default App;
