export function formatFcfa(value?: number | null): string {
  if (value === null || value === undefined || Number.isNaN(value)) {
    return "—";
  }

  return `${new Intl.NumberFormat("fr-FR").format(Math.round(value))} FCFA`;
}

export function formatCompactFcfa(value?: number | null): string {
  if (value === null || value === undefined || Number.isNaN(value)) {
    return "—";
  }

  if (Math.abs(value) >= 1_000_000) {
    return `${(value / 1_000_000).toFixed(1).replace(".", ",")} M FCFA`;
  }

  if (Math.abs(value) >= 1_000) {
    return `${Math.round(value / 1_000)} k FCFA`;
  }

  return formatFcfa(value);
}

export function formatDate(value?: string | null): string {
  if (!value) {
    return "—";
  }

  const date = new Date(value);

  if (Number.isNaN(date.getTime())) {
    return value;
  }

  return new Intl.DateTimeFormat("fr-FR").format(date);
}

/** Human label for the `type_publication` column (`offre_emploi`, `appel_offre`). */
export function formatPublicationType(value: string): string {
  if (value === "appel_offre") {
    return "Appel d'offres";
  }

  if (value === "offre_emploi") {
    return "Offre d'emploi";
  }

  return value;
}
