interface AvatarProps {
  /** Nom complet ou raison sociale : on en tire les initiales et la couleur. */
  name: string;
  size?: "sm" | "md" | "lg";
  className?: string;
}

/*
 * Couleur déterministe : la même organisation retombe toujours sur la même
 * teinte, ce qui ancre la mémoire visuelle entre deux écrans. Les paires
 * (fond, texte) reprennent les teintes « extend » de DashLite (dim + pleine),
 * en dur pour ne pas polluer le thème Tailwind avec des noms qui entreraient
 * en collision (`blue`, `purple`… existent déjà).
 */
const PALETTE = [
  { bg: "#e9f2fe", fg: "#1676fb" }, // azure
  { bg: "#e2f8f1", fg: "#0b7a5e" }, // teal
  { bg: "#efecff", fg: "#816bff" }, // purple
  { bg: "#ffebf3", fg: "#d6336c" }, // pink
  { bg: "#fff3e9", fg: "#e8590c" }, // orange
  { bg: "#e1edfe", fg: "#2c3782" }, // indigo
];

const SIZES = {
  sm: "h-7 w-7 text-xs",
  md: "h-9 w-9 text-sm",
  lg: "h-12 w-12 text-base",
} as const;

function hash(value: string): number {
  let acc = 0;
  for (let i = 0; i < value.length; i += 1) {
    acc = (acc * 31 + value.charCodeAt(i)) >>> 0;
  }
  return acc;
}

function initials(name: string): string {
  const words = name.trim().split(/\s+/).filter(Boolean);

  if (words.length === 0) {
    return "?";
  }
  if (words.length === 1) {
    return words[0].slice(0, 2).toUpperCase();
  }
  return (words[0][0] + words[1][0]).toUpperCase();
}

export default function Avatar({
  name,
  size = "md",
  className = "",
}: AvatarProps) {
  const color = PALETTE[hash(name.toLowerCase()) % PALETTE.length];

  return (
    <span
      aria-hidden="true"
      style={{ backgroundColor: color.bg, color: color.fg }}
      className={`inline-flex shrink-0 select-none items-center justify-center rounded-full font-bold ${SIZES[size]} ${className}`}
    >
      {initials(name)}
    </span>
  );
}
