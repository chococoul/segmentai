import { useEffect, useState } from "react";

const QUERY = "(max-width: 1023px)";

/**
 * Vrai sous 1024 px.
 *
 * Les tableaux à cinq ou six colonnes ne tiennent pas sur un téléphone : même
 * avec un défilement horizontal, les en-têtes sont coupés et l'action de la
 * ligne devient invisible. Les pages concernées affichent alors une liste de
 * cartes plutôt qu'un tableau, et gardent le tableau au-delà.
 */
export function useCompactLayout(): boolean {
  const [compact, setCompact] = useState(
    () => typeof window !== "undefined" && window.matchMedia(QUERY).matches,
  );

  useEffect(() => {
    const media = window.matchMedia(QUERY);

    const onChange = (event: MediaQueryListEvent) => setCompact(event.matches);

    media.addEventListener("change", onChange);

    return () => media.removeEventListener("change", onChange);
  }, []);

  return compact;
}
