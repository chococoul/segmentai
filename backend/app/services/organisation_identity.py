"""Identité des organisations : un client = un nom.

Le site source écrit la même société de plusieurs façons. Ce module porte la
seule règle de rapprochement de l'application, pour que la liste des clients,
la page Publications et le portefeuille ne racontent pas trois histoires.

Deux niveaux, volontairement séparés :

* **Normalisation** (`normalize_key`) — casse, espaces et accents. « ADRA
  MALI », « ADRA Mali  » et « ADRA Màli » sont la même chaîne ; ce n'est pas
  une interprétation.
* **Alias confirmés** (`CONFIRMED_ALIASES`) — deux libellés réellement
  différents pour une même société. Un alias n'entre ici que sur confirmation
  humaine ; on n'invente pas de rapprochement flou, qui fusionnerait un siège
  et sa filiale sans preuve.

Le nom d'affichage retenu est le nom légal complet : il porte l'information,
là où l'abréviation la suppose.
"""

from __future__ import annotations

import unicodedata

# Clé = forme rencontrée, normalisée (minuscules, espaces réduits).
# Valeur = nom d'affichage retenu.
#
# « SOMISY » n'est que le sigle de « Societe des Mines de Syama (SOMISY-SA) » :
# confirmation client du 12/11/2026. Les deux graphies existent dans
# `publications`, `tenders` et les archives.
CONFIRMED_ALIASES: dict[str, str] = {
    "somisy": "Societe des Mines de Syama (SOMISY-SA)",
    # Le site écrit l'ambassade américaine de deux façons selon les offres :
    # « US Embassy » (18 actes récents) et « Embassy of the United States of
    # America » (225 actes historiques). Sans cet alias, la fiche ne voit que
    # l'historique et conclut à tort à 237 jours de silence.
    "us embassy": "Embassy of the United States of America",
    # Sigles, coquilles et raisons sociales d'un même client, vérifiés par
    # l'audit de données du 26/11/2026 (`audit_data_quality.py`). Chaque paire
    # est soit une abréviation contenue dans le nom complet, soit une coquille
    # d'une lettre. Les homonymes douteux (PACT / Social Impact, Capital /
    # Capital Drilling, Avocats sans frontières / ASF Canada…) ne sont
    # volontairement PAS fusionnés : ce sont des entités distinctes.
    "mag": "Mines Advisory Group (MAG)",
    "gblobal rh plus": "GLOBAL RH PLUS",
    "muso": "Muso",
    "ong muso": "Muso",
    "organisation muso": "Muso",
    "itm": "CABINET ITM SARL",
    "le cabinet itm sarl": "CABINET ITM SARL",
    "sos villages d'enfants": "SOS Villages d'Enfants Mali",
    "agra": "Agra Mali",
    "ultim mines operations": "Ultim Mines Operations Mali",
    "fao mali": "FAO",
    "coris bank": "Coris Bank International Mali",
    "helvetas": "Helvetas Mali",
    "accord": "Acord",
    # « Capital » est la graphie tronquée de « Capital Drilling » (forage
    # minier) : mêmes postes (HSE Safety Officer, foreurs, comptables,
    # techniciens) sur la même période. Vérifié le 26/11/2026.
    "capital": "Capital Drilling",
    # « Talents » est l'abréviation de « TALENTS PLUS CONSEILS MALI » (cabinet
    # de recrutement). Confirmation client le 26/11/2026.
    "talents": "TALENTS PLUS CONSEILS MALI",
    # Préférence d'affichage accentuée : les clés sont sans accent, donc les
    # deux graphies tombent sur la même clé.
    "humanite et inclusion": "Humanité et Inclusion",
    "medecins du monde belgique": "Médecins du Monde Belgique",
    "sante monde": "Santé Monde",
}


def normalize_key(value: str | None) -> str | None:
    """Clé de rapprochement : casse, espaces et accents ignorés.

    `None` et chaîne vide renvoient `None` : une organisation sans nom n'est
    pas une organisation.

    Les accents sont retirés (« Santé Monde » et « SANTE MONDE » tombent sur
    la même clé) : c'est une normalisation mécanique, pas une interprétation.
    """

    if value is None:
        return None

    decomposed = unicodedata.normalize("NFKD", str(value))
    without_accents = "".join(
        char for char in decomposed if not unicodedata.combining(char)
    )

    key = " ".join(without_accents.split()).lower()
    return key or None


# Libellés utilisés par le site pour les offres dont l'employeur est
# confidentiel (« Une Société de la place », « La filiale d'un Groupe
# multinational industriel »…). Ce sont de VRAIS clients qui paient mais ne
# veulent pas être identifiés : on les garde dans le portefeuille. On les
# distingue seulement pour ne JAMAIS fusionner automatiquement deux libellés
# génériques entre eux — ils peuvent désigner des clients différents.
CONFIDENTIAL_PREFIXES = (
    "une societe",
    "une nouvelle societe",
    "un etablissement",
    "la filiale",
)


def is_confidential_employer(value: str | None) -> bool:
    """Vrai si le nom est un libellé d'employeur confidentiel (masqué par le site)."""

    key = normalize_key(value)
    if key is None:
        return False

    return key.startswith(CONFIDENTIAL_PREFIXES)


def canonical_name(
    value: str | None,
    aliases: dict[str, str] | None = None,
) -> str | None:
    """Nom d'affichage d'une organisation, alias confirmés appliqués.

    `aliases` permet d'injecter les alias humains persistés (`organisation_alias`)
    sans changer la table `CONFIRMED_ALIASES`. Les alias injectés priment.
    """
    key = normalize_key(value)
    if key is None:
        return None

    merged = dict(CONFIRMED_ALIASES)
    if aliases:
        merged.update(aliases)

    return merged.get(key, " ".join(str(value).split()))


def canonical_key(
    value: str | None,
    aliases: dict[str, str] | None = None,
) -> str | None:
    """Clé rapprochement canonique : nom canonique normalisé."""

    name = canonical_name(value, aliases)
    if name is None:
        return None

    return normalize_key(name)
