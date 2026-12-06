interface CardProps {
  /** Titre affiché dans l'en-tête (facultatif) ; accepte un nœud pour loger une icône. */
  title?: React.ReactNode;
  /** Action alignée à droite de l'en-tête (bouton, lien, filtre…). */
  action?: React.ReactNode;
  children: React.ReactNode;
  className?: string;
  /** Sans bordure intérieure : le contenu touche le haut de la carte. */
  flush?: boolean;
}

/*
 * Équivalent du `nk-card` de DashLite : en-tête (titre + outils), puis corps.
 * La carte porte `overflow-hidden` pour que les tableaux et listes qui
 * débordent respectent l'arrondi des coins.
 */
export default function Card({
  title,
  action,
  children,
  className = "",
  flush = false,
}: CardProps) {
  return (
    <section
      className={`overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm ${className}`}
    >
      {(title || action) && (
        <header className="flex items-center justify-between gap-3 border-b border-slate-100 px-5 py-4">
          {title && (
            <h3 className="text-lg font-bold text-ink">{title}</h3>
          )}
          {action}
        </header>
      )}

      <div className={flush ? "" : "p-5"}>{children}</div>
    </section>
  );
}
