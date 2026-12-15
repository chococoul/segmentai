"""M2 — alias d'identité confirmés humainement.

Un doublon proposé n'est pas un doublon confirmé. Cette couche persiste les
alias humains, sans renommer les sources ni fusionner automatiquement.

Table `organisation_alias` :
    organisation_brut       nom rencontré
    organisation_canonique  nom retenu
    statut                  `confirme` / `rejete`
    verifie_par             humain
    verifie_le              date
    preuve                  note / URL / raison
    source                  d'où vient la proposition
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import text
from sqlalchemy.engine import Engine

from app.services.organisation_identity import normalize_key

TABLE = "organisation_alias"


def _init(engine: Engine) -> None:
    """Crée la table si absente (idempotent)."""

    with engine.begin() as conn:
        conn.execute(
            text(
                f"""
                CREATE TABLE IF NOT EXISTS {TABLE} (
                    id SERIAL PRIMARY KEY,
                    organisation_brut TEXT NOT NULL,
                    organisation_canonique TEXT NOT NULL,
                    statut TEXT NOT NULL DEFAULT 'confirme',
                    verifie_par TEXT,
                    verifie_le TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    preuve TEXT,
                    source TEXT,
                    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
        )


def confirmed_aliases(engine: Engine) -> dict[str, str]:
    """Alias confirmés : clé normalisée -> nom canonique."""

    _init(engine)
    try:
        with engine.connect() as conn:
            rows = conn.execute(
                text(
                    f"""
                    SELECT organisation_brut, organisation_canonique
                    FROM {TABLE}
                    WHERE statut = 'confirme'
                    """
                )
            ).all()
    except Exception:
        return {}

    out: dict[str, str] = {}
    for brut, canonique in rows:
        key = normalize_key(brut)
        if key and canonique:
            out[key] = canonique
    return out


def confirm_alias(
    engine: Engine,
    *,
    organisation_brut: str,
    organisation_canonique: str,
    verifie_par: str | None = None,
    preuve: str | None = None,
    source: str | None = None,
) -> dict[str, Any]:
    """Confirme humainement `brut -> canonique`. Pas de fusion source."""

    brut = " ".join(str(organisation_brut).split())
    canonique = " ".join(str(organisation_canonique).split())
    if not brut or not canonique:
        raise ValueError("organisation_brut et organisation_canonique requis")

    _init(engine)
    with engine.begin() as conn:
        conn.execute(
            text(
                f"""
                DELETE FROM {TABLE}
                WHERE lower(trim(organisation_brut)) = lower(trim(:brut))
                """
            ),
            {"brut": brut},
        )
        conn.execute(
            text(
                f"""
                INSERT INTO {TABLE} (
                    organisation_brut,
                    organisation_canonique,
                    statut,
                    verifie_par,
                    verifie_le,
                    preuve,
                    source
                ) VALUES (
                    :brut, :canonique, 'confirme', :verifie_par, :verifie_le, :preuve, :source
                )
                """
            ),
            {
                "brut": brut,
                "canonique": canonique,
                "verifie_par": verifie_par,
                "verifie_le": datetime.now(),
                "preuve": preuve,
                "source": source,
            },
        )

    return {
        "organisation_brut": brut,
        "organisation_canonique": canonique,
        "statut": "confirme",
        "cle": normalize_key(brut),
        "verifie_par": verifie_par,
        "preuve": preuve,
        "source": source,
    }


def reject_alias(
    engine: Engine,
    *,
    organisation_brut: str,
    organisation_canonique: str,
    verifie_par: str | None = None,
    preuve: str | None = None,
    source: str | None = None,
) -> dict[str, Any]:
    """Rejette humainement une paire proposée. Pas de fusion."""

    brut = " ".join(str(organisation_brut).split())
    canonique = " ".join(str(organisation_canonique).split())
    _init(engine)
    with engine.begin() as conn:
        conn.execute(
            text(
                f"""
                INSERT INTO {TABLE} (
                    organisation_brut,
                    organisation_canonique,
                    statut,
                    verifie_par,
                    verifie_le,
                    preuve,
                    source
                ) VALUES (
                    :brut, :canonique, 'rejete', :verifie_par, :verifie_le, :preuve, :source
                )
                """
            ),
            {
                "brut": brut,
                "canonique": canonique,
                "verifie_par": verifie_par,
                "verifie_le": datetime.now(),
                "preuve": preuve,
                "source": source,
            },
        )

    return {
        "organisation_brut": brut,
        "organisation_canonique": canonique,
        "statut": "rejete",
        "cle": normalize_key(brut),
    }
