export type BadgeTone =
  | "success"
  | "warning"
  | "danger"
  | "info"
  | "accent"
  | "neutral";

interface BadgeProps {
  children: React.ReactNode;
  /** Couleur sémantique du badge. Défaut `neutral`. */
  tone?: BadgeTone;
  /** `soft` = fond teinté (13 %), `solid` = couleur pleine. Défaut `soft`. */
  variant?: "soft" | "solid";
  /** Pastille de couleur devant le texte (repère visuel, non significative). */
  dot?: boolean;
  className?: string;
}

/*
 * Le badge « dim » est la signature visuelle de DashLite : fond à 13 % de la
 * couleur + texte en couleur pleine. Le texte est toutefois assombri par
 * rapport au token d'origine (ex. success #1ee0ac est trop pâle pour être
 * lisible sur son propre fond teinté) : on garde la TEINTE, on corrige le
 * contraste.
 */
const TONES: Record<BadgeTone, { soft: string; solid: string }> = {
  success: {
    soft: "bg-success-dim text-emerald-700",
    solid: "bg-success text-emerald-950",
  },
  warning: {
    soft: "bg-warning-dim text-amber-700",
    solid: "bg-warning text-amber-950",
  },
  danger: {
    soft: "bg-danger-dim text-red-700",
    solid: "bg-danger text-white",
  },
  info: {
    soft: "bg-info-dim text-cyan-700",
    solid: "bg-info text-cyan-950",
  },
  accent: {
    soft: "bg-accent-dim text-indigo-700",
    solid: "bg-accent text-white",
  },
  neutral: {
    soft: "bg-slate-100 text-slate-600",
    solid: "bg-slate-700 text-white",
  },
};

const DOTS: Record<BadgeTone, string> = {
  success: "bg-success",
  warning: "bg-warning",
  danger: "bg-danger",
  info: "bg-info",
  accent: "bg-accent",
  neutral: "bg-slate-400",
};

export default function Badge({
  children,
  tone = "neutral",
  variant = "soft",
  dot = false,
  className = "",
}: BadgeProps) {
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-xs font-semibold ${TONES[tone][variant]} ${className}`}
    >
      {dot && (
        <span
          aria-hidden="true"
          className={`h-1.5 w-1.5 rounded-full ${DOTS[tone]}`}
        />
      )}
      {children}
    </span>
  );
}
