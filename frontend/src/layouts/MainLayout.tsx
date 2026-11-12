import {
  BarChart3,
  Users,
  FileText,
  LayoutDashboard,
  RotateCcw,
  ShieldCheck,
  Bot,
  Settings,
} from "lucide-react";
import type { LucideIcon } from "lucide-react";
import { NavLink } from "react-router-dom";

const navigation: { to: string; label: string; icon: LucideIcon; end?: boolean }[] =
  [
    { to: "/", label: "Tableau de bord", icon: LayoutDashboard, end: true },
    { to: "/customers", label: "Clients", icon: Users },
    { to: "/publications", label: "Publications", icon: FileText },
    { to: "/analytic", label: "Analytics", icon: BarChart3 },
    { to: "/reactivation-clients", label: "Réactivation", icon: RotateCcw },
    { to: "/veille", label: "Preuves de veille", icon: ShieldCheck },
    { to: "/automations", label: "Automatisations", icon: Bot },
    { to: "/settings", label: "Paramètres", icon: Settings },
  ];

export default function MainLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <div className="flex min-h-screen bg-slate-100">
      <aside className="w-72 shrink-0 bg-slate-900 text-white p-6 sticky top-0 h-screen overflow-y-auto">
        <div className="mb-10 flex items-center gap-3">
          <img
            src="/assets/images/logo1.png"
            alt="SegmentAI"
            className="h-12 w-12 rounded-lg object-contain bg-white/5"
          />

          <div>
            <p className="text-lg font-bold leading-tight">SegmentAI</p>

            <p className="text-xs text-slate-400 mt-1">Business Intelligence</p>
          </div>
        </div>

        <nav className="space-y-1">
          {navigation.map(({ to, label, icon: Icon, end }) => (
            <NavLink
              key={to}
              to={to}
              end={end}
              className={({ isActive }) =>
                `flex items-center gap-3 rounded-lg px-3 py-2 text-sm transition-colors ${
                  isActive
                    ? "bg-blue-600 text-white font-medium"
                    : "text-slate-300 hover:bg-white/10 hover:text-white"
                }`
              }
            >
              <Icon size={18} />
              {label}
            </NavLink>
          ))}
        </nav>
      </aside>

      <main className="flex-1 min-w-0 p-8">{children}</main>
    </div>
  );
}
