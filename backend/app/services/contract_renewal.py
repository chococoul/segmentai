"""M3 — renouvellement de contrat : heuristique → survie.

Petit échantillon réel : pas de modèle complexe caché. On expose une
**baseline heuristique** et une **estimation survie non paramétrique**
(Kaplan-Meier) à côté. Rien n'est fusionné, résilié, renouvelé, facturé ou
envoyé automatiquement.

Survie :
* `renouvele`      = événement renouvellement ;
* `resilie`        = événement résiliation ;
* `expire`         = événement expiration sans renouvellement ;
* `actif`          = censure à droite ;
* horizon          = jours (ex. 90 pour J-90) ;
* `survival_probability` = probabilité qu'aucun événement renouvellement ne soit
  survenu d'ici l'horizon selon Kaplan-Meier.

Sortie `human_review=true`, `auto_action=false`.
"""

from __future__ import annotations

from dataclasses import dataclass, asdict
from datetime import date, datetime
from typing import Iterable

import calendar

SEUIL_SOUS_CONSOMMATION = 50
SEUIL_SUR_CONSOMMATION = 120
HORIZON_RENOUVELLEMENT_JOURS = 90

STATUTS_RENOUVELLEMENT = {"renouvele", "renouvelé"}
STATUTS_RESILIATION = {"resilie", "résilié", "non renouveler"}
STATUTS_EXPIRATION = {"expire", "expiré"}
STATUTS_ACTIF = {"actif"}


@dataclass
class RenewalAssessment:
    """Évaluation renouvellement, recommandation humaine."""

    contrat_id: int | None
    organisation: str
    nom_contrat: str
    horizon_jours: int
    probabilite_renouvellement: float
    probabilite_resiliation: float
    probabilite_expiration: float
    survival_probability: float
    baseline_heuristique: dict
    facteurs_positifs: list[str]
    facteurs_negatifs: list[str]
    modele: str
    confiance: str
    human_review: bool = True
    auto_action: bool = False

    def to_dict(self) -> dict:
        return asdict(self)


def _parse_date(value) -> date | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value)[:10])
    except Exception:
        return None


def _duration_jours(contrat: dict) -> float | None:
    """Durée contrat connue en jours. `None` si dates absentes."""

    debut = _parse_date(contrat.get("date_debut"))
    fin = _parse_date(contrat.get("date_fin"))
    if not debut or not fin:
        return None
    return max(0.0, (fin - debut).days)


def _jours_avant_fin(contrat: dict, today: date | None = None) -> int | None:
    fin = _parse_date(contrat.get("date_fin"))
    if not fin:
        return None
    today = today or date.today()
    return (fin - today).days


def _statut(contrat: dict) -> str:
    return str(contrat.get("statut") or "").strip().lower()


def add_months(value, months: int) -> str:
    """Ajoute `months` mois, même logique que D3K `addMonths`."""

    d = _parse_date(value)
    if d is None:
        return ""
    if not isinstance(months, int) or months <= 0:
        raise ValueError("La durée du renouvellement est invalide.")

    total = d.year * 12 + (d.month - 1) + months
    year = total // 12
    month = total % 12 + 1
    last_day = calendar.monthrange(year, month)[1]
    day = min(d.day, last_day)

    return date(year, month, day).isoformat()


def renewal_base_date(expires_at, today: date | None = None) -> str:
    """Base D3K : échéance actuelle si valide, sinon date du renouvellement."""

    if today is None:
        today = date.today()
    elif isinstance(today, str):
        today = _parse_date(today) or date.today()
    elif isinstance(today, datetime):
        today = today.date()

    fin = _parse_date(expires_at)

    if fin is None:
        raise ValueError(
            "La date d'expiration est invalide. Corrigez-la avant de renouveler."
        )

    still_valid = (fin - today).days >= 0
    base = fin if still_valid else today
    return base.isoformat()


def suggest_renewal_date(
    expires_at,
    months: int = 12,
    today: date | None = None,
) -> str:
    """Nouvelle échéance : `renewalBaseDate` + `months`."""

    base = renewal_base_date(expires_at, today=today)
    new_expiration = add_months(base, months)
    if not new_expiration or new_expiration == _parse_date(expires_at).isoformat():
        # D3K refuse une échéance inchangée.
        raise ValueError("La nouvelle échéance n'a pas pu être calculée.")
    return new_expiration


def format_duration(months: int) -> str:
    """1 an / 6 mois / N mois."""

    if months == 12:
        return "1 an"
    if months == 24:
        return "2 ans"
    if months == 36:
        return "3 ans"
    if months == 6:
        return "6 mois"
    return f"{months} mois"


def _taux(contrat: dict) -> float | None:
    value = contrat.get("taux_consommation")
    if value is None:
        return None
    try:
        return float(value)
    except Exception:
        return None


def _event_renewal(contrat: dict) -> bool:
    return _statut(contrat) in STATUTS_RENOUVELLEMENT


def _event_cancellation(contrat: dict) -> bool:
    statut = _statut(contrat)
    return statut in STATUTS_RESILIATION or statut in STATUTS_EXPIRATION


def kaplan_meier_survival(
    samples: Iterable[tuple[float, bool]],
    t: float,
) -> float:
    """Kaplan-Meier S(t), censure à droite.

    `samples` : `(time, event)` ; `time` durée avant événement ou censure ;
    `event=True` si événement observé. `S(t)` produit `(1 - d/n)`.
    """

    rows = sorted(
        (max(0.0, float(time)), bool(event))
        for time, event in samples
        if time is not None and float(time) >= 0.0
    )
    if not rows:
        return 1.0

    survival = 1.0
    n = len(rows)
    i = 0

    while i < len(rows):
        time = rows[i][0]
        if time > t:
            break

        at_risk = n - i
        d = 0
        while i < len(rows) and rows[i][0] == time:
            if rows[i][1]:
                d += 1
            i += 1

        if d > 0 and at_risk > 0:
            survival *= max(0.0, 1.0 - d / at_risk)

    return max(0.0, min(1.0, survival))


def _km_for_event(
    contracts: list[dict],
    *,
    event_fn,
    horizon: int,
) -> float | None:
    samples = []
    for c in contracts:
        duration = _duration_jours(c)
        if duration is None:
            continue
        samples.append((duration, event_fn(c)))

    if len(samples) < 2:
        return None

    s = kaplan_meier_survival(samples, float(horizon))
    return s


def baseline_heuristique(contrat: dict, horizon: int = HORIZON_RENOUVELLEMENT_JOURS) -> dict:
    """Baseline heuristique actuelle, rendue explicite."""

    statut = _statut(contrat)
    taux = _taux(contrat)
    jours_avant = _jours_avant_fin(contrat)

    p_ren = 0.50
    p_res = 0.10
    p_exp = 0.10
    positifs: list[str] = []
    negatifs: list[str] = []

    if statut in STATUTS_RENOUVELLEMENT:
        p_ren = 0.85
        p_res = 0.05
        p_exp = 0.05
        positifs.append("statut déjà renouvelé / reconduit")
    elif statut in STATUTS_RESILIATION:
        p_ren = 0.05
        p_res = 0.85
        p_exp = 0.05
        negatifs.append("statut résiliation / non renouveler")
    elif statut in STATUTS_EXPIRATION:
        p_ren = 0.10
        p_res = 0.15
        p_exp = 0.65
        negatifs.append("contrat expiré sans renouvellement")
    elif statut in STATUTS_ACTIF:
        positifs.append("contrat actif")

    if taux is not None:
        if taux < SEUIL_SOUS_CONSOMMATION:
            p_ren = max(0.0, p_ren - 0.15)
            p_res = min(1.0, p_res + 0.20)
            negatifs.append(
                f"sous-consommation : taux={taux:g}% < {SEUIL_SOUS_CONSOMMATION}%"
            )
        elif taux > SEUIL_SUR_CONSOMMATION:
            p_ren = min(1.0, p_ren + 0.10)
            p_res = max(0.0, p_res - 0.05)
            positifs.append(
                f"sur-consommation : taux={taux:g}% > {SEUIL_SUR_CONSOMMATION}%"
            )
        else:
            positifs.append(f"usage dans les clous : taux={taux:g}%")

    if jours_avant is not None:
        if jours_avant < 0:
            p_ren = max(0.0, p_ren - 0.05)
            p_exp = min(1.0, p_exp + 0.10)
            negatifs.append(f"échéance passée de {-jours_avant} j")
        elif jours_avant <= horizon:
            positifs.append(f"dans l'horizon J-{horizon} ({jours_avant} j)")
        else:
            positifs.append(f"échéance lointaine ({jours_avant} j)")

    # Remettre à jour les probabilités lisibles.
    return {
        "probabilite_renouvellement": round(max(0.0, min(1.0, p_ren)), 4),
        "probabilite_resiliation": round(max(0.0, min(1.0, p_res)), 4),
        "probabilite_expiration": round(max(0.0, min(1.0, p_exp)), 4),
        "facteurs_positifs": positifs,
        "facteurs_negatifs": negatifs,
    }


def renewal_assessment(
    contrat: dict,
    *,
    horizon: int = HORIZON_RENOUVELLEMENT_JOURS,
    training: list[dict] | None = None,
) -> dict:
    """Renouvellement : baseline + Kaplan-Meier, humain requis."""

    contracts = training if training is not None else [contrat]
    base = baseline_heuristique(contrat, horizon=horizon)

    # Kaplan-Meier renouvellement.
    km_ren_survival = _km_for_event(
        contracts,
        event_fn=_event_renewal,
        horizon=horizon,
    )
    km_cancel_survival = _km_for_event(
        contracts,
        event_fn=_event_cancellation,
        horizon=horizon,
    )

    # `None` = pas assez d'historique. `_km_*_survival` = S(horizon).
    km_ren = None if km_ren_survival is None else 1.0 - km_ren_survival
    km_cancel = None if km_cancel_survival is None else 1.0 - km_cancel_survival

    p_ren = base["probabilite_renouvellement"]
    p_res = base["probabilite_resiliation"]
    p_exp = base["probabilite_expiration"]

    # Mélange prudent baseline + survie si assez d'historique.
    if km_ren is not None:
        p_ren = round(0.5 * p_ren + 0.5 * km_ren, 4)
    if km_cancel is not None:
        # Résiliation + expiration : on garde les deux visibles, on injecte
        # seulement une partie dans `probabilite_resiliation`.
        p_res = round(0.5 * p_res + 0.5 * km_cancel, 4)

    p_ren = max(0.0, min(1.0, p_ren))
    p_res = max(0.0, min(1.0, p_res))
    p_exp = max(0.0, min(1.0, p_exp))

    # `survival_probability` : pas encore renouvelé d'ici horizon selon KM.
    if km_ren_survival is not None:
        survival_probability = km_ren_survival
    else:
        survival_probability = 1.0 - p_ren

    n_events = sum(
        1 for c in contracts
        if _event_renewal(c) or _event_cancellation(c)
    )
    if n_events >= 5:
        confiance = "moyenne"
    elif n_events >= 2:
        confiance = "faible_moyenne"
    else:
        confiance = "faible"

    return RenewalAssessment(
        contrat_id=contrat.get("id"),
        organisation=str(contrat.get("organisation") or ""),
        nom_contrat=str(contrat.get("nom_contrat") or contrat.get("nom") or ""),
        horizon_jours=horizon,
        probabilite_renouvellement=p_ren,
        probabilite_resiliation=p_res,
        probabilite_expiration=p_exp,
        survival_probability=round(survival_probability, 4),
        baseline_heuristique=base,
        facteurs_positifs=base["facteurs_positifs"],
        facteurs_negatifs=base["facteurs_negatifs"],
        modele=(
            "baseline_heuristique + kaplan_meier"
            if km_ren is not None or km_cancel is not None
            else "baseline_heuristique"
        ),
        confiance=confiance,
    ).to_dict()
