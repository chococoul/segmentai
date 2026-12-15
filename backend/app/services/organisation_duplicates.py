"""M2 — Résolution d'identité non supervisée.

But : proposer des paires de doublons, pas les fusionner automatiquement.

Deux niveaux restent séparés :

* normalisation mécanique (`organisation_identity.normalize_key`) ;
* alias confirmés humains (`CONFIRMED_ALIASES`, `organisation_alias`).

Ce module ajoute une **détection non supervisée** : blocage + score de paire.
Il ne modifie pas la base, ne réécrit pas les publications, ne fusionne rien.
Un doublon proposé doit être confirmé puis aliasé explicitement.
"""

from __future__ import annotations

import difflib
import re
from collections import defaultdict
from dataclasses import dataclass, asdict
from typing import Iterable

from sqlalchemy import text
from sqlalchemy.engine import Engine

from app.services.organisation_alias import confirmed_aliases
from app.services.organisation_identity import (
    canonical_name,
    is_confidential_employer,
    normalize_key,
)

# Suffixes juridiques ignorés pour le rapprochement. On garde le nom légal
# complet pour l'affichage, on ne fusionne pas seulement pour un suffixe.
LEGAL_SUFFIXES = {
    "sa",
    "sarl",
    "sas",
    "suarl",
    "ltd",
    "limited",
    "cie",
    "co",
    "company",
    "gmbh",
    "inc",
    "llc",
    "plc",
    "s.a.",
    "s.a.r.l.",
}

# Mots vides qui ne doivent pas créer un blocage ni une ressemblance.
STOPWORDS = {
    "de",
    "du",
    "des",
    "la",
    "le",
    "les",
    "d",
    "l",
    "et",
    "d'",
    "l'",
    "the",
    "of",
    "and",
    "for",
    "in",
    "on",
    "en",
    "au",
    "aux",
    "une",
    "un",
    "pour",
    "par",
}

# Tables connues. On tente chaque requête indépendamment : absence de table ou
# colonne ne casse pas l'inventaire.
NAME_SOURCES: tuple[tuple[str, str, str], ...] = (
    ("publications", "organization", "publication"),
    ("tenders", "organization", "appel_offre"),
    ("publications_archive", "organization", "publication_archive"),
    ("tenders_archive", "organization", "appel_offre_archive"),
    ("contrats", "organisation", "contrat"),
    ("organisation_verification", "organisation", "verification"),
    ("client_loss_history", "organisation", "perte"),
    ("client_reactivation_history", "organisation", "relance"),
    ("client_notes", "organisation", "note"),
    ("client_campaigns", "organisation", "campagne"),
    # Vues/tables de scoring : le moteur peut nommer un compte différemment des
    # publications brutes. On inventorie les noms réellement scorés.
    ("client_activities", "organisation", "activite"),
    ("client_interactions_realtime", "organisation", "scoring_realtime"),
    ("client_interactions", "organisation", "scoring_archive"),
)


@dataclass
class DuplicateCandidate:
    """Paire proposée, non fusionnée."""

    org_a: str
    org_b: str
    score: float
    reason: str
    key_a: str
    key_b: str
    source: str = "unsupervised"
    human_status: str = "a_confirmer"

    def to_dict(self) -> dict:
        return asdict(self)


def _tokens(value: str) -> list[str]:
    """Tokens normalisés, sans accents/casse/espaces, sans mots vides."""

    key = normalize_key(value) or ""
    raw = re.split(r"[^a-z0-9]+", key)
    tokens = [
        token
        for token in raw
        if token and token not in STOPWORDS and token not in LEGAL_SUFFIXES
    ]
    return tokens


def _identity_key(value: str) -> str:
    """Clé rapprochement : normalisée + suffixes juridiques retirés."""

    key = normalize_key(value) or ""
    tokens = [t for t in re.split(r"[^a-z0-9]+", key) if t]
    kept = [t for t in tokens if t not in LEGAL_SUFFIXES and t not in STOPWORDS]
    return " ".join(kept or tokens)


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    union = a | b
    if not union:
        return 0.0
    return len(a & b) / len(union)


def _containment(a: set[str], b: set[str]) -> float:
    """Rapport si l'un des noms est inclus dans l'autre."""

    if not a or not b:
        return 0.0
    if a <= b or b <= a:
        return 1.0
    inter = len(a & b)
    return inter / min(len(a), len(b))


def _acronym_match(a: str, b: str) -> bool:
    """Vrai si `a` est un sigle contenu dans les initiales de `b`."""

    short = re.sub(r"[^a-z0-9]", "", a.lower())
    tokens = _tokens(b)
    if len(short) < 2 or len(tokens) < 2:
        return False
    initials = "".join(t[0] for t in tokens)
    return short == initials


def _string_similarity(a: str, b: str) -> float:
    return difflib.SequenceMatcher(None, a, b).ratio()


def pair_score(a: str, b: str) -> tuple[float, str]:
    """Score 0..1 + raison lisible. Ne conclut pas à la fusion."""

    if not a or not b:
        return 0.0, ""

    if is_confidential_employer(a) or is_confidential_employer(b):
        return 0.0, "employeur_confidentiel"

    na = _identity_key(a)
    nb = _identity_key(b)

    if na == nb:
        return 1.0, "clé_normalisée_identique"

    ta = set(_tokens(a))
    tb = set(_tokens(b))
    jaccard = _jaccard(ta, tb)
    containment = _containment(ta, tb)
    string_sim = _string_similarity(na, nb)

    # Un nom court totalement inclus dans un nom long est un bon candidat, mais
    # pas une preuve : « Fekola » vs « Mine Fekola » oui ; « Capital » vs
    # « Capital Drilling » oui, mais humain doit trancher.
    score = max(jaccard, containment * 0.95, string_sim)

    reasons = []
    if containment >= 1.0:
        reasons.append("containment")
    if jaccard >= 0.5:
        reasons.append(f"jaccard={jaccard:.2f}")
    if string_sim >= 0.85:
        reasons.append(f"string={string_sim:.2f}")
    if _acronym_match(a, b) or _acronym_match(b, a):
        score = max(score, 0.90)
        reasons.append("sigle")

    if not reasons:
        reasons.append(f"string={string_sim:.2f}")

    return round(score, 4), "+".join(reasons)


def _blocks(name: str) -> set[str]:
    """Clés de blocage pour éviter O(n²)."""

    key = _identity_key(name)
    tokens = _tokens(name)
    blocks = {key}

    if tokens:
        blocks.add(tokens[0])
        blocks.add("".join(t[0] for t in tokens))
        for token in tokens:
            blocks.add(token)

    return {b for b in blocks if b}


def find_duplicate_candidates(
    names: Iterable[str],
    *,
    min_score: float = 0.82,
    include_normalized: bool = True,
    limit: int | None = None,
    aliases: dict[str, str] | None = None,
) -> list[dict]:
    """Propose des paires doublons non supervisées, sans fusion.

    `names` : liste brute de noms. On dédoublonne les graphies identiques après
    normalisation, puis on compare les variantes restantes par blocage.
    """

    # nom brut -> variantes originales. On conserve `canonical_name` pour le
    # nom proposé, mais on ne supprime pas la variant sans candidat explicite.
    variants: dict[str, list[str]] = defaultdict(list)
    canonical: dict[str, str] = {}

    for raw in names:
        if raw is None:
            continue
        name = " ".join(str(raw).split())
        if not name:
            continue
        key = normalize_key(name) or ""
        if not key:
            continue
        variants[key].append(name)
        canonical[key] = canonical_name(name, aliases) or name

    # Candidats déjà normalisés identiques : inclus seulement si demandé.
    candidates: list[DuplicateCandidate] = []
    if include_normalized:
        for key, vals in variants.items():
            uniq = sorted(set(vals))
            if len(uniq) > 1:
                for i in range(len(uniq)):
                    for j in range(i + 1, len(uniq)):
                        candidates.append(
                            DuplicateCandidate(
                                org_a=uniq[i],
                                org_b=uniq[j],
                                score=1.0,
                                reason="variantes_brutes_même_clé",
                                key_a=key,
                                key_b=key,
                            )
                        )

    # Variantes à comparer : on compare les clés normalisées distinctes, mais
    # on saute les employeurs confidentiels.
    keys = [
        k for k in variants.keys()
        if not is_confidential_employer(variants[k][0])
    ]
    # Nom proposé pour chaque clé : canonique si alias humain, sinon premier vu.
    label = {
        k: canonical.get(k) or variants[k][0]
        for k in keys
    }

    # Blocage.
    block_map: dict[str, set[str]] = defaultdict(set)
    for key in keys:
        name = variants[key][0]
        for block in _blocks(name):
            block_map[block].add(key)

    compared: set[tuple[str, str]] = set()
    for block_keys in block_map.values():
        block_keys = sorted(block_keys)
        if len(block_keys) < 2:
            continue
        for i in range(len(block_keys)):
            for j in range(i + 1, len(block_keys)):
                pair = (block_keys[i], block_keys[j])
                if pair in compared:
                    continue
                compared.add(pair)

                # Si `canonical_name` résout déjà la même entité, pas de paire.
                if label[pair[0]] == label[pair[1]]:
                    continue

                a = variants[pair[0]][0]
                b = variants[pair[1]][0]
                score, reason = pair_score(a, b)
                if score < min_score:
                    continue

                candidates.append(
                    DuplicateCandidate(
                        org_a=label[pair[0]],
                        org_b=label[pair[1]],
                        score=score,
                        reason=reason,
                        key_a=_identity_key(a),
                        key_b=_identity_key(b),
                    )
                )

    # Dédoublonner les paires.
    seen = set()
    out = []
    for cand in candidates:
        pk = tuple(sorted((cand.org_a, cand.org_b)))
        if pk in seen:
            continue
        seen.add(pk)
        out.append(cand.to_dict())

    out.sort(key=lambda c: (-c["score"], c["org_a"], c["org_b"]))
    if limit is not None:
        out = out[:limit]
    return out


def _safe_names(engine: Engine, table: str, column: str) -> list[str]:
    """Noms bruts d'une source, ou [] si table/colonne absente."""

    try:
        with engine.connect() as conn:
            rows = conn.execute(
                text(f'SELECT "{column}" AS name FROM {table}')
            ).scalars().all()
    except Exception:
        return []

    return [str(v) for v in rows if v is not None and str(v).strip()]


def organisation_name_inventory(
    engine: Engine,
    *,
    extra_names: Iterable[str] | None = None,
) -> list[dict]:
    """Inventaire non supervisé des noms par source."""

    counts: dict[str, dict] = {}

    def add(raw: str, source: str) -> None:
        name = " ".join(raw.split())
        if not name:
            return
        key = normalize_key(name) or name.lower()
        entry = counts.setdefault(
            key,
            {
                "nom_brut": name,
                "cle": key,
                "canonique": canonical_name(name) or name,
                "confidentiel": is_confidential_employer(name),
                "total": 0,
                "sources": defaultdict(int),
                "variantes": set(),
            },
        )
        entry["total"] += 1
        entry["sources"][source] += 1
        entry["variantes"].add(name)

    for table, column, source in NAME_SOURCES:
        for name in _safe_names(engine, table, column):
            add(name, source)

    for name in extra_names or []:
        add(str(name), "extra")

    rows = []
    for entry in counts.values():
        rows.append(
            {
                "nom_brut": entry["nom_brut"],
                "cle": entry["cle"],
                "canonique": entry["canonique"],
                "confidentiel": entry["confidentiel"],
                "total": entry["total"],
                "sources": dict(entry["sources"]),
                "variantes": sorted(entry["variantes"]),
            }
        )

    rows.sort(key=lambda r: (-r["total"], r["cle"]))
    return rows


def duplicate_report(
    engine: Engine,
    *,
    min_score: float = 0.82,
    limit: int | None = 200,
) -> dict:
    """Rapport M2 : inventaire + paires proposées, rien de fusionné."""

    inventory = organisation_name_inventory(engine)
    names = [row["nom_brut"] for row in inventory]
    aliases = confirmed_aliases(engine)
    all_candidates = find_duplicate_candidates(
        names,
        min_score=min_score,
        limit=None,
        aliases=aliases,
    )
    candidates = all_candidates if limit is None else all_candidates[:limit]

    return {
        "phase": "M2",
        "mode": "non_supervise",
        "auto_merge": False,
        "inventory_count": len(inventory),
        "candidate_count": len(all_candidates),
        "returned": len(candidates),
        "min_score": min_score,
        "inventory": inventory,
        "candidates": candidates,
    }
