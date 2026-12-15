"""Réponses JSON tolérantes aux valeurs manquantes de pandas.

Le moteur analytique travaille avec pandas : un ratio calculé sur zéro ligne,
un rythme inconnu ou une date absente produisent ``NaN`` / ``NaT``. Or la
norme JSON ne connaît pas ces valeurs, et ``json.dumps`` lève une erreur
(``Out of range float values are not JSON compliant``) qui se transforme en
HTTP 500 côté API.

FastAPI utilise Starlette, qui sérialise avec ``allow_nan=False``. On
remplace donc la classe de réponse par défaut : les ``NaN`` et les infinis
deviennent ``null``, ce que le frontend sait déjà interpréter (« donnée non
disponible »).

Ce comportement est volontairement global : il protège tous les endpoints,
y compris ceux qui n'ont pas encore de nettoyage explicite.
"""

from __future__ import annotations

import math

from starlette.responses import JSONResponse


def _clean(value):
    """Remplace récursivement NaN et infinis par ``None``."""
    if isinstance(value, float):
        return None if math.isnan(value) or math.isinf(value) else value
    if isinstance(value, dict):
        return {key: _clean(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_clean(item) for item in value]
    return value


class SafeJSONResponse(JSONResponse):
    """JSONResponse qui ne peut pas échouer sur une valeur pandas."""

    media_type = "application/json"

    def render(self, content) -> bytes:
        import json

        return json.dumps(
            _clean(content),
            ensure_ascii=False,
            allow_nan=False,
            indent=None,
            separators=(",", ":"),
        ).encode("utf-8")
