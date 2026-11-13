import { useEffect, useId, useRef, useState } from "react";
import type { ReactNode } from "react";
import { createPortal } from "react-dom";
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

interface Position {
  left: number;
  top: number;
  width: number;
  above: boolean;
}

/**
 * Explication courte au survol, sans dépendance externe.
 *
 * Le déclencheur est un vrai `button` : la bulle s'ouvre aussi au clavier
 * (Tab) et au clic sur mobile, là où le survol n'existe pas. Une infobulle
 * réservée à la souris serait illisible sur téléphone.
 *
 * La bulle est rendue dans un portail, en `fixed`, et non dans la carte : les
 * cartes du bandeau utilisent `backdrop-blur`, ce qui crée un contexte
 * d'empilement. Une bulle en `absolute` restait donc coincée sous la carte
 * voisine, texte tronqué au milieu du mot. Le portail la place au-dessus de
 * tout, et la position est mesurée à l'ouverture puis ramenée dans la fenêtre.
 */
export default function InfoTooltip({
  trigger,
  label,
  children,
  className = "",
  align = "right",
}: InfoTooltipProps) {
  const [position, setPosition] = useState<Position | null>(null);
  const containerRef = useRef<HTMLSpanElement>(null);
  const pinnedRef = useRef(false);
  const id = useId();

  const show = () => {
    const anchor = containerRef.current?.getBoundingClientRect();

    if (!anchor) {
      return;
    }

    const width = Math.min(BUBBLE_WIDTH, window.innerWidth - 2 * MARGIN);
    const ideal = align === "left" ? anchor.left : anchor.right - width;
    const maxLeft = window.innerWidth - MARGIN - width;

    const above =
      window.innerHeight - anchor.bottom < ESTIMATED_HEIGHT &&
      anchor.top > ESTIMATED_HEIGHT;

    setPosition({
      left: Math.min(Math.max(ideal, MARGIN), Math.max(MARGIN, maxLeft)),
      top: above ? anchor.top - 8 : anchor.bottom + 8,
      width,
      above,
    });
  };

  // Sur écran tactile, le navigateur envoie `mouseenter` juste avant `click`.
  // Un simple basculement refermait donc la bulle dans le même geste : au
  // clic on épingle, et c'est un appui à l'extérieur ou Échap qui referme.
  const unpin = () => {
    if (!pinnedRef.current) {
      setPosition(null);
    }
  };

  useEffect(() => {
    if (!position) {
      return;
    }

    const close = () => {
      pinnedRef.current = false;
      setPosition(null);
    };

    const onPointerDown = (event: PointerEvent) => {
      if (!containerRef.current?.contains(event.target as Node)) {
        close();
      }
    };

    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        close();
      }
    };

    // Une position `fixed` ne suit pas le défilement : on referme plutôt que
    // de laisser une bulle détachée de son libellé.
    window.addEventListener("scroll", close, true);
    window.addEventListener("resize", close);
    document.addEventListener("pointerdown", onPointerDown);
    document.addEventListener("keydown", onKeyDown);

    return () => {
      window.removeEventListener("scroll", close, true);
      window.removeEventListener("resize", close);
      document.removeEventListener("pointerdown", onPointerDown);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, [position]);

  return (
    <span
      ref={containerRef}
      className={`relative inline-flex ${className}`}
      onMouseEnter={() => {
        if (!pinnedRef.current) show();
      }}
      onMouseLeave={unpin}
    >
      <button
        type="button"
        aria-label={label}
        aria-describedby={position ? id : undefined}
        aria-expanded={position !== null}
        className="inline-flex items-center gap-1 rounded text-left focus:outline-none focus-visible:ring-2 focus-visible:ring-blue-500 focus-visible:ring-offset-2"
        onFocus={show}
        onBlur={unpin}
        onClick={() => {
          pinnedRef.current = true;
          show();
        }}
      >
        {trigger}
        {/* `opacity` plutôt qu'une couleur fixe : l'icône reste lisible sur
            une carte claire comme sur le bandeau bleu foncé du dashboard. */}
        <Info size={14} aria-hidden="true" className="shrink-0 opacity-60" />
      </button>

      {position &&
        createPortal(
          <span
            role="tooltip"
            id={id}
            style={{
              left: position.left,
              top: position.top,
              width: position.width,
              transform: position.above ? "translateY(-100%)" : undefined,
            }}
            className="pointer-events-none fixed z-[100] rounded-xl bg-slate-900 px-3 py-2 text-xs font-normal leading-relaxed text-white shadow-lg ring-1 ring-white/15"
          >
            {children}
          </span>,
          document.body,
        )}
    </span>
  );
}
