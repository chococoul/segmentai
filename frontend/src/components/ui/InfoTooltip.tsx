import { useId, useState } from "react";
import type { ReactNode } from "react";
import { Info } from "lucide-react";

interface InfoTooltipProps {
  /** Texte visible qui déclenche la bulle (survol, focus ou clic). */
  trigger: ReactNode;
  /** Nom accessible du bouton, pour les lecteurs d'écran. */
  label: string;
  /** Contenu de la bulle. */
  children: ReactNode;
  className?: string;
}

/**
 * Explication courte au survol, sans dépendance externe.
 *
 * Le déclencheur est un vrai `button` : la bulle s'ouvre aussi au clavier
 * (Tab) et au clic sur mobile, là où le survol n'existe pas. Une infobulle
 * réservée à la souris serait illisible sur téléphone.
 */
export default function InfoTooltip({
  trigger,
  label,
  children,
  className = "",
}: InfoTooltipProps) {
  const [open, setOpen] = useState(false);
  const id = useId();

  return (
    <span className={`relative inline-flex ${className}`}>
      <button
        type="button"
        aria-label={label}
        aria-describedby={open ? id : undefined}
        aria-expanded={open}
        className="inline-flex items-center gap-1 rounded text-left focus:outline-none focus-visible:ring-2 focus-visible:ring-blue-500 focus-visible:ring-offset-2"
        onMouseEnter={() => setOpen(true)}
        onMouseLeave={() => setOpen(false)}
        onFocus={() => setOpen(true)}
        onBlur={() => setOpen(false)}
        onClick={() => setOpen((value) => !value)}
      >
        {trigger}
        <Info size={14} aria-hidden="true" className="text-slate-400" />
      </button>

      {open && (
        <span
          role="tooltip"
          id={id}
          className="absolute right-0 top-6 z-20 w-72 max-w-[calc(100vw-2rem)] rounded-xl bg-slate-900 px-3 py-2 text-xs font-normal leading-relaxed text-white shadow-lg"
        >
          {children}
        </span>
      )}
    </span>
  );
}
