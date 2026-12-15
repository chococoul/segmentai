import { useEffect, useState } from "react";
import {
  BarChart3,
  Users,
  FileText,
  LayoutDashboard,
  Menu,
  RotateCcw,
  ShieldCheck,
  Bot,
  Settings,
  X,
  CalendarClock,
  ListChecks,
} from "lucide-react";
import type { LucideIcon } from "lucide-react";
import { NavLink } from "react-router-dom";

import { DEMO_MODE } from "../lib/demo";
import { clearSession, getStoredUser } from "../lib/auth";

const navigation: {
  to: string;
  label: string;
  icon: LucideIcon;
  end?: boolean;
}[] = [
  { to: "/", label: "Aujourd'hui", icon: ListChecks, end: true },
  { to: "/pilotage", label: "Pilotage", icon: LayoutDashboard },
  { to: "/contrats", label: "Contrats", icon: CalendarClock },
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
  const [open, setOpen] = useState(false);
  const user = getStoredUser();

  // n8n n'est pas déployé sur la démonstration publique : l'écran
  // « Automatisations » n'afficherait qu'une erreur de connexion.
  const sections = DEMO_MODE
    ? navigation.filter((item) => item.to !== "/automations")
    : navigation;

  // Échap referme le tiroir : sans ça, un clavier reste piégé dans le menu.
  useEffect(() => {
    if (!open) {
      return;
    }

    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setOpen(false);
      }
    };

    window.addEventListener("keydown", onKeyDown);

    return () => window.removeEventListener("keydown", onKeyDown);
  }, [open]);

  return (
    <div className="min-h-screen bg-slate-100">
      {/* Barre mobile : le menu latéral de 288 px ne tient pas sur téléphone. */}
      <header className="sticky top-0 z-40 flex items-center justify-between gap-3 bg-ink px-4 py-3 text-white lg:hidden">
        <div className="flex min-w-0 items-center gap-2.5">
          <img
            src="/assets/images/logo1.png"
            alt=""
            className="h-9 w-9 rounded-lg bg-white/5 object-contain"
          />

          <div className="min-w-0">
            <p className="font-bold leading-tight">SegmentAI</p>
            <p className="text-[11px] text-slate-400">Business Intelligence</p>
          </div>
        </div>

        <button
          type="button"
          onClick={() => setOpen((value) => !value)}
          aria-label={open ? "Fermer le menu" : "Ouvrir le menu"}
          aria-expanded={open}
          aria-controls="app-nav"
          className="rounded-lg p-2 transition hover:bg-white/10 focus:outline-none focus-visible:ring-2 focus-visible:ring-blue-500"
        >
          {open ? <X size={20} /> : <Menu size={20} />}
        </button>
      </header>

      <div className="flex">
        {open && (
          <div
            className="fixed inset-0 z-30 bg-slate-900/50 lg:hidden"
            aria-hidden="true"
            onClick={() => setOpen(false)}
          />
        )}

        <aside
          id="app-nav"
          className={`fixed inset-y-0 left-0 z-40 flex w-72 shrink-0 flex-col overflow-y-auto bg-ink p-6 text-white transition-transform duration-200 lg:sticky lg:top-0 lg:h-screen ${
            open ? "translate-x-0" : "-translate-x-full lg:translate-x-0"
          }`}
        >
          <div className="mb-10 hidden items-center gap-3 lg:flex">
            <img
              src="/assets/images/logo1.png"
              alt="SegmentAI"
              className="h-12 w-12 rounded-lg bg-white/5 object-contain"
            />

            <div>
              <p className="text-lg font-bold leading-tight">SegmentAI</p>
              <p className="mt-1 text-xs text-slate-400">
                Business Intelligence
              </p>
            </div>
          </div>

          <div className="mb-6 flex items-center justify-between lg:hidden">
            <p className="text-xs font-semibold uppercase tracking-wider text-slate-400">
              Navigation
            </p>
            <button
              type="button"
              onClick={() => setOpen(false)}
              aria-label="Fermer le menu"
              className="rounded-lg p-1.5 hover:bg-white/10"
            >
              <X size={18} />
            </button>
          </div>

          <nav className="space-y-1">
            {sections.map(({ to, label, icon: Icon, end }) => (
              <NavLink
                key={to}
                to={to}
                end={end}
                onClick={() => setOpen(false)}
                className={({ isActive }) =>
                  `flex items-center gap-3 rounded-lg px-3 py-2 text-sm transition-colors ${
                    isActive
                      ? "bg-accent font-medium text-white"
                      : "text-slate-300 hover:bg-white/10 hover:text-white"
                  }`
                }
              >
                <Icon size={18} aria-hidden="true" />
                {label}
              </NavLink>
            ))}
          </nav>

          <div className="mt-auto pt-8 space-y-3">
            {!DEMO_MODE && user && (
              <div className="rounded-lg border border-white/10 bg-white/5 p-3">
                <p className="text-xs font-semibold text-white truncate">
                  {user.nom || user.email}
                </p>
                <p className="mt-1 text-[11px] text-slate-400 truncate">
                  {user.email} · {user.role}
                </p>
                <button
                  type="button"
                  onClick={() => {
                    clearSession();
                    window.location.href = "/login";
                  }}
                  className="mt-3 text-[11px] font-medium text-slate-300 hover:text-white"
                >
                  Se déconnecter
                </button>
              </div>
            )}

            {DEMO_MODE && (
              <div className="rounded-lg border border-white/10 bg-white/5 p-3">
                <p className="text-xs font-semibold text-white">
                  Démonstration publique
                </p>
                <p className="mt-1 text-[11px] leading-relaxed text-slate-400">
                  Données entièrement synthétiques. Instance en lecture
                  seule : les modifications sont désactivées.
                </p>
              </div>
            )}
          </div>
        </aside>

        <main className="min-w-0 flex-1 p-4 sm:p-6 lg:p-8">{children}</main>
      </div>
    </div>
  );
}
