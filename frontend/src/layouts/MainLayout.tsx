import {
  BarChart3,
  Users,
  Target,
  Bot,
  Settings,
  RotateCcw,
} from "lucide-react";
import { Link } from "react-router-dom";

export default function MainLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <div className="flex min-h-screen bg-slate-100">
      <aside className="w-72 bg-slate-900 text-white p-6">
        <div className="mb-10 flex items-center gap-3">
          <img
            src="../../assets/images/logo.png"
            alt="Malibaara Insights"
            className="w-24 h-24 object-contain"
          />
          <div>
            <h1 className="text-xl font-bold text-white leading-tight">
              Malibaara Insights
            </h1>

            <p className="text-xs text-slate-400 mt-1">Business Intelligence</p>
          </div>
        </div>

        <nav className="space-y-4">
          <Link to="/" className="flex items-center gap-3">
            <BarChart3 size={18} />
            Tableau de bord
          </Link>

          <Link to="/reactivation-clients" className="flex items-center gap-3">
            <RotateCcw size={18} />
            Réactivation Clients
          </Link>
          <Link to="/automations" className="flex items-center gap-3">
            <Bot size={18} />
            Automatisations
          </Link>

          <Link to="/settings" className="flex items-center gap-3">
            <Settings size={18} />
            Paramètres
          </Link>
        </nav>
      </aside>

      <main className="flex-1 p-8">{children}</main>
    </div>
  );
}
