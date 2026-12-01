"""Jeux de démonstration synthétiques (phase 3).

Un même moteur de scoring, deux métiers : seuls les événements, les variables
et les seuils changent (voir `backend/config/verticals/`). Ces jeux de données
servent à prouver que la plateforme n'est pas codée pour Malibaara.

Les données sont **déterministes** : à graine et date de référence égales, on
obtient exactement les mêmes lignes. Elles sont datées relativement à la date
de référence pour que la récence, le rythme et le churn restent lisibles.

Chaque profil incarne un cas de gestion :

- e-commerce : VIP, régulier, occasionnel, à risque, dormant, perdu, nouveau,
  gros taux de retour ;
- cabinet : patient fidèle, régulier, à risque, dormant, perdu, nouveau,
  fort taux d'absence.
"""

from __future__ import annotations

import json
import random
import re
import shutil
import unicodedata
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from typing import Any, Iterable

from .bronze import ingest_records
from .config import PROJECT_DIR, bronze_dir, ensure_dirs

DEMO_DIR = PROJECT_DIR / "data" / "demo"
DEMO_TENANTS = ("ecommerce", "cabinet")

# Au-delà de deux ans, l'historique n'apporte plus rien à la démonstration.
MAX_HISTORY_DAYS = 730


@dataclass(frozen=True)
class Profil:
    """Un client synthétique et son comportement attendu."""

    nom: str
    ville: str
    categorie: str
    rythme: int          # jours entre deux événements
    dernier: int         # jours depuis le dernier événement
    volume: int          # nombre d'événements visés
    panier: int          # valeur unitaire moyenne (FCFA)
    taux_special: float  # remboursements (e-commerce) / absences (cabinet)


ECOMMERCE: tuple[Profil, ...] = (
    # Fidèles : récents, fréquents, forte valeur.
    Profil("Faso Market", "Bamako", "E-commerce", 7, 2, 50, 45_000, 0.02),
    Profil("Sahel Électronique", "Bamako", "E-commerce", 10, 6, 45, 30_000, 0.04),
    # Réguliers.
    Profil("Bamako Beauté", "Bamako", "E-commerce", 14, 12, 28, 18_000, 0.05),
    Profil("Kora Sport", "Ségou", "E-commerce", 21, 20, 24, 22_000, 0.06),
    # Occasionnel : peu d'événements, mais récent.
    Profil("Djoliba Librairie", "Bamako", "E-commerce", 35, 35, 14, 7_500, 0.04),
    # À risque : le compte décroche (silence, retours, petit panier).
    Profil("Kènè Boutique", "Sikasso", "E-commerce", 25, 60, 8, 4_000, 0.25),
    Profil("N'Goni Maison", "Bamako", "E-commerce", 30, 75, 30, 30_000, 0.08),
    # Dormants : gros volume passé, silence long, pas encore fermés.
    Profil("Mali Papeterie", "Bamako", "E-commerce", 20, 150, 25, 12_000, 0.05),
    Profil("Timbuktu Artisanat", "Tombouctou", "E-commerce", 25, 230, 22, 20_000, 0.07),
    # Perdu : au-delà du seuil de fermeture automatique.
    Profil("Niger Import", "Gao", "E-commerce", 15, 420, 30, 55_000, 0.06),
    # Nouveau : un seul achat, très récent.
    Profil("Atelier Wax", "Bamako", "E-commerce", 30, 4, 1, 15_000, 0.0),
    # Retours élevés : récent et fréquent, mais la valeur fuit.
    Profil("Sira Cosmetics", "Bamako", "E-commerce", 8, 9, 42, 12_000, 0.30),
    # À reconquérir : ancien, rare, et surtout remboursé.
    Profil("Petit Comptoir", "Kayes", "E-commerce", 45, 130, 3, 2_500, 0.67),
)

CABINET: tuple[Profil, ...] = (
    # Fidèles.
    Profil("Cabinet Santé Plus", "Bamako", "Cabinet médical", 10, 2, 40, 15_000, 0.02),
    Profil("Dentaire du Fleuve", "Bamako", "Cabinet médical", 14, 5, 35, 25_000, 0.05),
    # Réguliers.
    Profil("Cabinet Kati", "Kati", "Cabinet médical", 21, 15, 24, 12_000, 0.08),
    Profil("Médecine du Travail", "Bamako", "Cabinet médical", 30, 28, 18, 20_000, 0.10),
    Profil("Généraliste Hamdallaye", "Bamako", "Cabinet médical", 28, 40, 12, 8_000, 0.05),
    Profil("Kinésithérapie ACI", "Bamako", "Cabinet médical", 16, 60, 18, 14_000, 0.07),
    # À risque.
    Profil("Ophtalmo Bamako", "Bamako", "Cabinet médical", 25, 80, 20, 18_000, 0.12),
    # Dormants.
    Profil("Pédiatrie Ségou", "Ségou", "Cabinet médical", 18, 150, 22, 10_000, 0.10),
    Profil("Cardio Point G", "Bamako", "Cabinet médical", 30, 240, 16, 30_000, 0.06),
    # Perdu.
    Profil("Cabinet Fermé", "Bamako", "Cabinet médical", 20, 430, 20, 15_000, 0.10),
    # Nouveau.
    Profil("Nouveau Cabinet", "Koutiala", "Cabinet médical", 30, 3, 1, 12_000, 0.0),
    # Absences élevées : récent et fréquent, mais le taux d'absence pénalise.
    Profil("Cabinet Absences", "Bamako", "Cabinet médical", 12, 10, 36, 15_000, 0.32),
    # À risque : le rythme est cassé et les absences s'accumulent.
    Profil("Laboratoire Baguineda", "Baguineda", "Cabinet médical", 40, 100, 8, 6_000, 0.38),
    # À reconquérir : deux visites anciennes, dont une manquée.
    Profil("Cabinet Oublié", "Bamako", "Cabinet médical", 60, 140, 2, 5_000, 0.50),
)

PROFILS: dict[str, tuple[Profil, ...]] = {
    "ecommerce": ECOMMERCE,
    "cabinet": CABINET,
}


def _slug(value: str) -> str:
    """Identifiant stable, sans accent ni caractère spécial."""

    normalized = unicodedata.normalize("NFKD", value)
    ascii_text = normalized.encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^a-z0-9]+", "-", ascii_text.lower()).strip("-")


def _offsets(profil: Profil, rng: random.Random) -> list[int]:
    """Jours écoulés depuis la référence, du plus récent au plus ancien."""

    offsets: list[int] = []
    offset = profil.dernier
    for _ in range(profil.volume):
        if offset > MAX_HISTORY_DAYS:
            break
        offsets.append(offset)
        # Un peu d'irrégularité : sans elle, le rythme médian serait parfait
        # et la détection de rupture de rythme ne serait jamais sollicitée.
        offset += max(1, round(profil.rythme * rng.uniform(0.75, 1.25)))
    return offsets


def _special_indices(count: int, taux: float, rng: random.Random) -> set[int]:
    """Indices des événements « spéciaux » (remboursement ou absence).

    On tire les indices une fois pour toutes au lieu de tirer un dé par
    événement : le taux obtenu colle au profil (un profil à 50 % produit
    réellement une absence sur deux), ce qui rend la démonstration lisible.
    """

    nombre = round(count * taux)
    if nombre <= 0:
        return set()
    return set(rng.sample(range(count), min(nombre, count)))


def _record(
    tenant_id: str,
    profil: Profil,
    index: int,
    offset: int,
    reference_date: date,
    event_type: str,
    unit_value: int,
    title: str,
) -> dict[str, Any]:
    occurred = reference_date - timedelta(days=offset)
    return {
        "source_ref": f"{tenant_id}-{_slug(profil.nom)}-{index:04d}",
        "event_type": event_type,
        "party_name": profil.nom,
        "occurred_on": occurred.isoformat(),
        "closing_on": None,
        "title": title,
        "category": profil.categorie,
        "location": profil.ville,
        "unit_value": unit_value,
        "is_active": offset <= 60,
        "source_url": f"https://demo.segmentai.local/{tenant_id}/{_slug(profil.nom)}",
    }


def generate_ecommerce(reference_date: date, seed: int = 42) -> list[dict[str, Any]]:
    """Commandes, paniers abandonnés et remboursements."""

    rng = random.Random(f"{seed}:ecommerce")
    records: list[dict[str, Any]] = []

    for profil in ECOMMERCE:
        offsets = _offsets(profil, rng)
        remboursements = _special_indices(len(offsets), profil.taux_special, rng)
        for index, offset in enumerate(offsets):
            montant = max(1_000, round(profil.panier * rng.uniform(0.7, 1.3)))
            if index in remboursements:
                event_type = "remboursement"
                unit_value = -montant
                title = "Remboursement"
            elif index % 9 == 8:
                event_type = "panier_abandonne"
                unit_value = 0
                title = "Panier abandonné"
            else:
                event_type = "commande"
                unit_value = montant
                title = "Commande"
            records.append(
                _record(
                    "ecommerce",
                    profil,
                    index,
                    offset,
                    reference_date,
                    event_type,
                    unit_value,
                    title,
                )
            )
    return records


def generate_cabinet(reference_date: date, seed: int = 42) -> list[dict[str, Any]]:
    """Rendez-vous honorés et rendez-vous manqués."""

    rng = random.Random(f"{seed}:cabinet")
    records: list[dict[str, Any]] = []

    for profil in CABINET:
        offsets = _offsets(profil, rng)
        absences = _special_indices(len(offsets), profil.taux_special, rng)
        for index, offset in enumerate(offsets):
            montant = max(1_000, round(profil.panier * rng.uniform(0.8, 1.2)))
            if index in absences:
                event_type = "absence"
                unit_value = 0
                title = "Rendez-vous manqué"
            else:
                event_type = "rendez_vous"
                unit_value = montant
                title = "Consultation"
            records.append(
                _record(
                    "cabinet",
                    profil,
                    index,
                    offset,
                    reference_date,
                    event_type,
                    unit_value,
                    title,
                )
            )
    return records


GENERATEURS = {
    "ecommerce": generate_ecommerce,
    "cabinet": generate_cabinet,
}


def write_jsonl(tenant_id: str, records: Iterable[dict[str, Any]]) -> Path:
    """Écrit le jeu brut sur disque : la démonstration reste inspectable."""

    ensure_dirs()
    DEMO_DIR.mkdir(parents=True, exist_ok=True)
    path = DEMO_DIR / f"{tenant_id}.jsonl"
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        for record in records:
            handle.write(json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n")
    return path


def reset_bronze(tenant_id: str) -> None:
    """Supprime le bronze d'un tenant de démonstration.

    Les tenants `ecommerce` et `cabinet` sont entièrement synthétiques : les
    réinitialiser est sûr et évite qu'une nouvelle date de référence ne
    s'empile sur l'ancienne (le lac est append-only par ailleurs).
    """

    if tenant_id not in DEMO_TENANTS:
        raise ValueError(f"Tenant de démonstration inconnu : {tenant_id}")
    path = bronze_dir(tenant_id)
    if path.exists():
        shutil.rmtree(path)


def build_tenant(
    tenant_id: str,
    *,
    reference_date: date | None = None,
    seed: int = 42,
    reset: bool = True,
) -> dict[str, Any]:
    """Génère, écrit puis ingère un jeu de démonstration."""

    if tenant_id not in GENERATEURS:
        raise ValueError(f"Tenant de démonstration inconnu : {tenant_id}")

    reference = reference_date or date.today()
    records = GENERATEURS[tenant_id](reference, seed=seed)
    if not records:
        raise RuntimeError(f"Aucun événement généré pour {tenant_id}")

    if reset:
        reset_bronze(tenant_id)

    path = write_jsonl(tenant_id, records)
    report = ingest_records(records, tenant_id=tenant_id, source="events")
    clients = len({record["party_name"] for record in records})

    return {
        "tenant_id": tenant_id,
        "reference_date": reference.isoformat(),
        "clients": clients,
        "events": len(records),
        "fichier": str(path),
        "rows_written": report.rows_written,
        "rows_rejected": report.rows_rejected,
        "run_id": report.run_id,
    }


def build_all(
    *,
    reference_date: date | None = None,
    seed: int = 42,
    tenants: Iterable[str] = DEMO_TENANTS,
    reset: bool = True,
) -> list[dict[str, Any]]:
    return [
        build_tenant(
            tenant_id,
            reference_date=reference_date,
            seed=seed,
            reset=reset,
        )
        for tenant_id in tenants
    ]
