// Spinner.tsx
//
// Indicateur de chargement réutilisable (même API que D3K-Console).
//
//   <Spinner />                                  // grow, md, couleur projet
//   <Spinner size="sm" decorative />             // dans un bouton
//   <Spinner variant="border" className="text-white" />
//
// La couleur suit `currentColor` : la classe par défaut `text-blue-600`
// applique la couleur du projet, et l'appelant peut la remplacer
// (`text-white`, `text-slate-400`…) en passant sa propre classe.

type SpinnerVariant = "grow" | "border";
type SpinnerSize = "sm" | "md" | "lg";

type Props = {
  variant?: SpinnerVariant;
  size?: SpinnerSize;
  /** Libellé lu par les lecteurs d'écran. */
  label?: string;
  /** Masque le spinner aux lecteurs d'écran (bouton déjà explicite). */
  decorative?: boolean;
  className?: string;
};

const SIZE_PX: Record<SpinnerSize, string> = {
  sm: "1rem",
  md: "2rem",
  lg: "2.75rem",
};

export default function Spinner({
  variant = "grow",
  size = "md",
  label = "Chargement…",
  decorative = false,
  className,
}: Props) {
  const dimension = SIZE_PX[size];

  const classes = [
    "inline-block shrink-0 align-[-0.125em]",
    variant === "grow"
      ? "rounded-full bg-current animate-pulse"
      : "rounded-full border-[0.2em] border-current border-r-transparent animate-spin",
    className ?? "text-blue-600",
  ].join(" ");

  const style =
    variant === "border" && size === "lg"
      ? { width: dimension, height: dimension, borderWidth: "0.3em" }
      : { width: dimension, height: dimension };

  return (
    <span
      className={classes}
      style={style}
      role={decorative ? undefined : "status"}
      aria-hidden={decorative ? true : undefined}
    >
      {!decorative && <span className="sr-only">{label}</span>}
    </span>
  );
}
