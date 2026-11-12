import { useId, useRef, useState } from "react";
import type { ReactNode } from "react";
import { Info } from "lucide-react";

/** Largeur maximale de la bulle (`w-72`), en pixels. */
const BUBBLE_WIDTH = 288;
/** Marge minimale gardée entre la bulle et le bord de la fenêtre. */
const MARGIN = 16;
/** Hauteur estimée sous laquelle la bulle ne tient plus : on l'ouvre vers le haut. */
const ESTIMATED_HEIGHT = 120;

interface InfoTooltipProps {
  /** Texte visible qui déclenche la bulle (survol, focus ou clic). */
  trigger: ReactNode;
  /** Nom accessible du bouton, pour les lecteurs d'écran. */
  label: string;
  /** Contenu de la bulle. */
  children: ReactNode;
  className?: string;
  /**
   * Côté d'ancrage préféré. `left` pour un libellé collé au bord gauche d'une
   * carte. La position est corrigée automatiquement pour rester dans l'écran.
   */
  align?: "left" | "right";
}

/**
 * Explication courte au survol, sans dépendance externe.
 *
 * Le déclencheur est un vrai `button` : la bulle s'ouvre aussi au clavier
 * (Tab) et au clic sur mobile, là où le survol n'existe pas. Une infobulle
 * réservée à la souris serait illisible sur téléphone.
 *
 * La position est mesurée à l'ouverture : sur une carte à droite, la bulle
 * s'ouvre vers la gauche ; près du bord, elle est ramenée dans la fenêtre ;
 * en bas d'écran, elle passe au-dessus du libellé.
 */
export default function InfoTooltip({
  trigger,
  label,
  children,
  className = "",
  align = "right",
}: InfoTooltipProps) {
  const [open, setOpen] = useState(false);
  const [left, setLeft] = useState(0);
  const [above, setAbove] = useState(false);
  const containerRef = useRef<HTMLSpanElement>(null);
  const id = useId();

  const show = () => {
    const anchor = containerRef.current?.getBoundingClientRect();

    if (anchor) {
      const width = Math.min(BUBBLE_WIDTH, window.innerWidth - 2 * MARGIN);
      const ideal = align === "left" ? anchor.left : anchor.right - width;
      const maxLeft = window.innerWidth - MARGIN - width;

      // Ramène la bulle dans la fenêtre, puis exprime l'écart par rapport au
      // conteneur (seul repère dont dispose le positionnement absolu).
      const clamped = Math.min(Math.max(ideal, MARGIN), Math.max(MARGIN, maxLeft));
      setLeft(clamped - anchor.left);
      setAbove(anchor.bottom + ESTIMATED_HEIGHT > window.innerHeight);
    }

    setOpen(true);
  };

  const hide = () => setOpen(false);

  return (
    <span
      ref={containerRef}
      className={`relative inline-flex ${className}`}
      onMouseEnter={show}
      onMouseLeave={hide}
    >
      <button
        type="button"
        aria-label={label}
        aria-describedby={open ? id : undefined}
        aria-expanded={open}
        className="inline-flex items-center gap-1 rounded text-left focus:outline-none focus-visible:ring-2 focus-visible:ring-blue-500 focus-visible:ring-offset-2"
        onFocus={show}
        onBlur={hide}
        onClick={() => (open ? hide() : show())}
      >
        {trigger}
        {/* `opacity` plutôt qu'une couleur fixe : l'icône reste lisible sur
            une carte claire comme sur le bandeau bleu foncé du dashboard. */}
        <Info size={14} aria-hidden="true" className="shrink-0 opacity-60" />
      </button>

      {open && (
        <span
          role="tooltip"
          id={id}
          style={{ left }}
          className={`absolute z-50 w-72 max-w-[calc(100vw-2rem)] rounded-xl bg-slate-900 px-3 py-2 text-xs font-normal leading-relaxed text-white shadow-lg ring-1 ring-white/15 ${
            above ? "bottom-full mb-2" : "top-6"
          }`}
        >
          {children}
        </span>
      )}
    </span>
  );
}
