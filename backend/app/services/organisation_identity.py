"""Identité des organisations : un client = un nom.

Le site source écrit la même société de plusieurs façons. Ce module porte la
seule règle de rapprochement de l'application, pour que la liste des clients,
la page Publications et le portefeuille ne racontent pas trois histoires.

Deux niveaux, volontairement séparés :

* **Normalisation** (`normalize_key`) — casse et espaces. « ADRA MALI » et
  « ADRA Mali  » sont la même chaîne ; ce n'est pas une interprétation.
* **Alias confirmés** (`CONFIRMED_ALIASES`) — deux libellés réellement
  différents pour une même société. Un alias n'entre ici que sur confirmation
  humaine ; on n'invente pas de rapprochement flou, qui fusionnerait un siège
  et sa filiale sans preuve.

Le nom d'affichage retenu est le nom légal complet : il porte l'information,
là où l'abréviation la suppose.
"""

from __future__ import annotations

# Clé = forme rencontrée, normalisée (minuscules, espaces réduits).
# Valeur = nom d'affichage retenu.
#
# « SOMISY » n'est que le sigle de « Societe des Mines de Syama (SOMISY-SA) » :
# confirmation client du 12/11/2026. Les deux graphies existent dans
# `publications`, `tenders` et les archives.
CONFIRMED_ALIASES: dict[str, str] = {
    "somisy": "Societe des Mines de Syama (SOMISY-SA)",
}


def normalize_key(value: str | None) -> str | None:
    """Clé de rapprochement : casse et espaces ignorés, accents conservés.

    `None` et chaîne vide renvoient `None` : une organisation sans nom n'est
    pas une organisation.
    """
    if value is None:
        return None

    key = " ".join(str(value).split()).lower()
    return key or None


def canonical_name(value: str | None) -> str | None:
    """Nom d'affichage d'une organisation, alias confirmés appliqués."""
    key = normalize_key(value)
    if key is None:
        return None

    return CONFIRMED_ALIASES.get(key, " ".join(str(value).split()))
