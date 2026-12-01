/**
 * Seuils uniques de l'indice de churn (sur 100).
 *
 * Ces seuils sont alignés sur le moteur de priorité du backend
 * (`client_score.priority`) afin qu'un même indice reçoive la même couleur
 * sur la fiche client, le tableau de bord et la liste de réactivation :
 *
 *   >= 80  → Critique (rouge)
 *   >= 60  → Haute   (orange)
 *   >= 30  → Normale (jaune)
 *   sinon  → Faible  (vert)
 *
 * Une seule grille, une seule lecture. Toute évolution doit se faire ici,
 * et non dans les pages qui l'utilisent.
 */
export const CHURN_SEUILS = {
  critique: 80,
  haute: 60,
  normale: 30,
} as const;

/** Couleur de texte (Tailwind) associée à un indice de churn. */
export function churnColor(score: number): string {
  if (score >= CHURN_SEUILS.critique) return "text-red-600";
  if (score >= CHURN_SEUILS.haute) return "text-orange-600";
  if (score >= CHURN_SEUILS.normale) return "text-yellow-600";
  return "text-green-600";
}

/** Couleur de fond de barre (Tailwind) associée à un indice de churn. */
export function churnBarColor(score: number): string {
  if (score >= CHURN_SEUILS.critique) return "bg-red-500";
  if (score >= CHURN_SEUILS.haute) return "bg-orange-500";
  if (score >= CHURN_SEUILS.normale) return "bg-yellow-500";
  return "bg-green-500";
}
