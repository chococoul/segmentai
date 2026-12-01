"""Moteur de scoring universel, piloté par configuration.

Le moteur ne connaît ni Malibaara, ni l'e-commerce, ni un cabinet : il reçoit
un DataFrame de portefeuille et un fichier YAML qui décrit les variables, les
seuils, les segments et les priorités. Une seule implémentation, plusieurs
lectures métier.

Les variables disponibles sont volontairement limitées à un vocabulaire
commun (récence, fréquence, valeur, rythme, taux de retour, taux d'absence) :
une configuration ne peut pas inventer une formule proprietary par secteur.
"""

from __future__ import annotations

import hashlib
from datetime import datetime
from pathlib import Path
from typing import Any

import duckdb
import pandas as pd
import yaml

from app.config import BACKEND_DIR

CONFIG_DIR = BACKEND_DIR / "config"
TENANTS_FILE = CONFIG_DIR / "tenants.yaml"

SUPPORTED_METRICS = {
    "days_since_last_event",
    "total_events",
    "ca_estime",
    "monetary",
    "panier_moyen",
    "refund_rate",
    "no_show_rate",
    "has_contract",
}

PRIORITY_ORDER = ["Critique", "Haute", "Normale", "Faible"]


def _read_yaml(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as handle:
        data = yaml.safe_load(handle)
    if not isinstance(data, dict):
        raise ValueError(f"{path}: un objet YAML est attendu")
    return data


def load_tenants(path: Path | None = None) -> dict[str, Any]:
    return _read_yaml(path or TENANTS_FILE)


def tenant_ids() -> list[str]:
    return [item["id"] for item in load_tenants().get("tenants", []) if item.get("actif", True)]


def tenant_entry(tenant_id: str) -> dict[str, Any]:
    for item in load_tenants().get("tenants", []):
        if item["id"] == tenant_id:
            return item
    raise KeyError(
        f"Tenant inconnu: {tenant_id}. Valeurs: {', '.join(tenant_ids())}"
    )


def load_config(tenant_id: str) -> dict[str, Any]:
    entry = tenant_entry(tenant_id)
    path = CONFIG_DIR / entry["config"]
    config = _read_yaml(path)
    config.setdefault("tenant_id", tenant_id)
    config.setdefault("label", entry.get("label", tenant_id))
    validate_config(config, path)
    return config


def _seuil(item: dict[str, Any]) -> float:
    """Palier d'une bande de seuils.

    Les segments et le churn codent sous ``min_score`` ; les priorités
    codent sous ``min``. On accepte les deux plutot que d'imposer un
    renommage dans trois YAML — mais on refuse une bande sans palier,
    qui produirait un segment faux silencieusement.
    """

    for cle in ("min_score", "min"):
        if cle in item:
            return float(item[cle])
    raise ValueError(
        f"bande sans palier (min_score ou min attendu) : {item!r}"
    )


def validate_config(config: dict[str, Any], path: Path | None = None) -> None:
    """Valide la configuration avant de scorer.

    Les erreurs sont explicites : une faute de seuil doit arrêter la chaîne,
    pas produire silencieusement des segments faux.
    """

    where = f" ({path})" if path else ""
    for key in ("id", "features", "score", "churn", "segments", "priority"):
        if key not in config:
            raise ValueError(f"Configuration{where}: clé manquante '{key}'")

    if not config["features"]:
        raise ValueError(f"Configuration{where}: aucune variable définie")

    for name, feature in config["features"].items():
        metric = feature.get("metric")
        if metric not in SUPPORTED_METRICS:
            raise ValueError(
                f"Configuration{where}: variable '{name}' utilise la métrique "
                f"inconnue '{metric}'. Valeurs: {', '.join(sorted(SUPPORTED_METRICS))}"
            )
        buckets = feature.get("buckets")
        if not buckets:
            raise ValueError(f"Configuration{where}: '{name}' n'a aucun seuil")
        finite = [b for b in buckets if b.get("max") is not None]
        if finite != sorted(finite, key=lambda b: b["max"]):
            raise ValueError(f"Configuration{where}: seuils de '{name}' non croissants")
        if buckets[-1].get("max") is not None:
            raise ValueError(
                f"Configuration{where}: le dernier seuil de '{name}' doit avoir max: null"
            )

    if float(config["score"].get("max", 0)) <= 0:
        raise ValueError(f"Configuration{where}: score.max doit être positif")

    for key in ("segments", "priority", "churn.bands"):
        section = config
        for part in key.split("."):
            section = section.get(part, []) if isinstance(section, dict) else []
        if not section:
            raise ValueError(f"Configuration{where}: '{key}' est vide")
        try:
            values = [_seuil(item) for item in section]
        except ValueError as exc:
            raise ValueError(f"Configuration{where}: '{key}' — {exc}") from exc
        if values != sorted(values, reverse=True):
            raise ValueError(
                f"Configuration{where}: '{key}' doit être trié par palier décroissant"
            )

    if _seuil(config["segments"][-1]) > 0:
        raise ValueError(f"Configuration{where}: les segments doivent couvrir le score 0")


def _metric_series(df: pd.DataFrame, metric: str, config: dict[str, Any]) -> pd.Series:
    if metric == "days_since_last_event":
        return pd.to_numeric(df.get("days_since_last_event"), errors="coerce")
    if metric == "total_events":
        return pd.to_numeric(df.get("total_events"), errors="coerce").fillna(0)
    if metric == "monetary":
        return pd.to_numeric(df.get("monetary"), errors="coerce").fillna(0)
    if metric == "ca_estime":
        return df["_ca_estime"]
    if metric == "panier_moyen":
        total = pd.to_numeric(df.get("total_events"), errors="coerce").replace(0, pd.NA)
        return (df["_ca_estime"] / total).astype(float)
    if metric == "refund_rate":
        total = pd.to_numeric(df.get("total_events"), errors="coerce").replace(0, pd.NA)
        refunds = pd.to_numeric(df.get("refunds"), errors="coerce").fillna(0)
        return (refunds / total).astype(float)
    if metric == "no_show_rate":
        total = pd.to_numeric(df.get("total_events"), errors="coerce").replace(0, pd.NA)
        absences = pd.to_numeric(df.get("absences"), errors="coerce").fillna(0)
        return (absences / total).astype(float)
    if metric == "has_contract":
        return df.get("has_contract", False).astype(int)
    raise ValueError(f"Métrique non implémentée: {metric}")


def _compute_value(df: pd.DataFrame, config: dict[str, Any]) -> pd.Series:
    value = config.get("value", {})
    mode = value.get("mode", "monetary")
    total = pd.Series(0.0, index=df.index)
    if mode in ("counts", "both"):
        for column, price in (value.get("counts") or {}).items():
            total = total + pd.to_numeric(df.get(column), errors="coerce").fillna(0) * float(price)
    if mode in ("monetary", "both"):
        total = total + pd.to_numeric(df.get("monetary"), errors="coerce").fillna(0)

    free = {str(item).strip().lower() for item in value.get("free_parties", [])}
    if free:
        organisation = df.get("organisation", pd.Series("", index=df.index)).astype(str).str.strip().str.lower()
        total = total.mask(organisation.isin(free), 0.0)
    return total.astype(float)


def _bucket_points(values: pd.Series, feature: dict[str, Any]) -> pd.Series:
    missing = float(feature.get("missing_points", 0))
    result = pd.Series(missing, index=values.index, dtype=float)
    remaining = pd.Series(True, index=values.index)
    numeric = pd.to_numeric(values, errors="coerce")
    result[numeric.isna()] = missing

    for bucket in feature["buckets"]:
        bound = bucket.get("max")
        if bound is None:
            points = float(bucket["points"])
            result[remaining & numeric.notna()] = points
            remaining[:] = False
            break
        mask = remaining & numeric.notna() & (numeric <= float(bound))
        result[mask] = float(bucket["points"])
        remaining &= ~mask
    return result


def _first_band(value: float, bands: list[dict[str, Any]]) -> dict[str, Any]:
    """Première bande dont le palier est atteint, paliers décroissants."""

    for band in sorted(bands, key=_seuil, reverse=True):
        if value >= _seuil(band):
            return band
    return bands[-1]


def score_frame(
    df: pd.DataFrame,
    config: dict[str, Any],
    *,
    reference_date: pd.Timestamp | None = None,
) -> pd.DataFrame:
    """Applique une configuration à un portefeuille déjà agrégé."""

    if df.empty:
        return pd.DataFrame()

    data = df.copy()
    reference = (reference_date or pd.Timestamp.today()).normalize()

    for column in ("total_events", "jobs", "tenders", "refunds", "absences", "monetary"):
        if column in data:
            data[column] = pd.to_numeric(data[column], errors="coerce").fillna(0)

    if "days_since_last_event" not in data or data["days_since_last_event"].isna().all():
        last = pd.to_datetime(data.get("last_event_on"), errors="coerce")
        data["days_since_last_event"] = (reference - last).dt.days
    data["days_since_last_event"] = (
        pd.to_numeric(data["days_since_last_event"], errors="coerce").fillna(9999).astype(int)
    )

    data["_ca_estime"] = _compute_value(data, config)

    adaptive = config.get("churn", {}).get("adaptive", {})
    floor_days = float(adaptive.get("floor_days", 30))
    rhythm = pd.to_numeric(data.get("median_gap_days"), errors="coerce").fillna(floor_days).clip(lower=floor_days)
    data["_silence_ratio"] = data["days_since_last_event"] / rhythm

    points: dict[str, pd.Series] = {}
    score = pd.Series(0.0, index=data.index)
    details: list[list[str]] = [[] for _ in range(len(data))]
    for name, feature in config["features"].items():
        metric_values = _metric_series(data, feature["metric"], config)
        feature_points = _bucket_points(metric_values, feature) * float(feature.get("weight", 1.0))
        points[name] = feature_points
        score = score + feature_points
        for position, value in enumerate(feature_points):
            details[position].append(f"{feature.get('label', name)} {value:g}")

    data["_score"] = score
    data["_feature_details"] = [" · ".join(item) for item in details]

    churn_cfg = config["churn"]
    cap = churn_cfg.get("cap", {})
    churn = score.map(lambda value: float(_first_band(value, churn_cfg["bands"])["value"]))
    if cap:
        churn = churn.mask(data["days_since_last_event"] >= int(cap["days"]), float(cap["value"]))
    data["_churn"] = churn

    data["_segment"] = score.map(
        lambda value: _first_band(value, config["segments"])["name"]
    )
    priority_bands = config["priority"]
    data["_priority"] = churn.map(lambda value: _first_band(value, priority_bands)["label"])
    data["_action"] = churn.map(
        lambda value: _first_band(value, priority_bands).get("action", "Suivi normal")
    )

    dormancy = config.get("dormancy", {})
    closure_days = int(config.get("closure", {}).get("days", 365))
    data["_closed_auto"] = data["days_since_last_event"] >= closure_days
    data["_lost"] = data.get("is_lost", False).astype(bool)
    data["_dormant"] = (
        (score >= float(dormancy.get("min_score", 999)))
        & (data["days_since_last_event"] >= int(dormancy.get("days", 999)))
        & (~data["_lost"])
        & (~data["_closed_auto"])
    )

    # Un grand compte dormant est critique même si son churn calculé est modéré.
    data.loc[data["_dormant"], "_priority"] = "Critique"
    data.loc[data["_dormant"], "_action"] = "Appel immédiat"

    # Rupture de rythme : remonte la priorité sans jamais la rétrograder.
    threshold = float(adaptive.get("threshold", 1.5))
    target = adaptive.get("priority", "Haute")
    target_rank = PRIORITY_ORDER.index(target) if target in PRIORITY_ORDER else len(PRIORITY_ORDER)
    rupture = (
        (data["_silence_ratio"] > threshold)
        & (~data["_dormant"])
        & (~data["_lost"])
        & (~data["_closed_auto"])
    )
    for index in data.index[rupture]:
        current = data.at[index, "_priority"]
        current_rank = PRIORITY_ORDER.index(current) if current in PRIORITY_ORDER else len(PRIORITY_ORDER)
        if current_rank > target_rank:
            data.at[index, "_priority"] = target
            data.at[index, "_action"] = adaptive.get("action", "Relance — rythme dépassé")

    data["tenant_id"] = config["tenant_id"]
    data["segment"] = data["_segment"]
    data["priority"] = data["_priority"]
    data["action"] = data["_action"]
    data["churn_probability"] = data["_churn"].astype(float)
    data["score"] = data["_score"].astype(float)
    data["score_max"] = float(config["score"]["max"])
    data["recency_days"] = data["days_since_last_event"].astype(int)
    data["frequency"] = pd.to_numeric(data.get("total_events"), errors="coerce").fillna(0).astype("int64")
    data["monetary"] = data["_ca_estime"].astype(float)
    data["ca_estime"] = data["_ca_estime"].astype(float)
    data["rhythm_days"] = rhythm.astype(float)
    data["silence_ratio"] = data["_silence_ratio"].astype(float)
    data["dormant"] = data["_dormant"].astype(bool)
    data["explanation"] = data.apply(
        lambda row: f"{row['_feature_details']} · churn {row['_churn']:.0f}/100", axis=1
    )
    data["updated_at"] = datetime.now()

    columns = [
        "tenant_id",
        "party_id",
        "organisation",
        "segment",
        "priority",
        "action",
        "churn_probability",
        "score",
        "score_max",
        "recency_days",
        "frequency",
        "monetary",
        "ca_estime",
        "rhythm_days",
        "silence_ratio",
        "dormant",
        "explanation",
        "updated_at",
    ]
    return data[[column for column in columns if column in data.columns]]


def config_fingerprint(config: dict[str, Any]) -> str:
    payload = yaml.safe_dump(config, sort_keys=True, allow_unicode=True).encode("utf-8")
    return hashlib.sha1(payload).hexdigest()[:12]


def _ensure_retention_table(conn, scored: pd.DataFrame) -> None:
    """Cree `main_gold.mart_retention` avec le schema du scoring.

    Piège evité : on ne copie PAS le schema de `mart_portfolio` (21
    colonnes) alors que le scoring n'en produit que 18 — l'insert echouerait
    sur « 21 columns but 18 values ». Le schema vient du frame lui-meme.

    La table est derivee, recalculee a chaque passage : si son schema a
    vieilli (colonne ajoutee au scoring), on la refait. C'est le seul
    endroit ou un DROP est legitimement autorise — aucune donnee source
    n'y est stockee.
    """

    conn.execute("create schema if not exists main_gold")

    existantes = {
        ligne[0]
        for ligne in conn.execute(
            "select column_name from information_schema.columns "
            "where table_schema = 'main_gold' and table_name = 'mart_retention'"
        ).fetchall()
    }
    attendues = set(scored.columns)

    if existantes and existantes == attendues:
        return

    if existantes:
        print(
            f"    ---  schema de mart_retention Obsolete "
            f"({len(existantes)} colonnes, {len(attendues)} attendues) : reconstruction"
        )
        conn.execute("drop table main_gold.mart_retention")

    # DuckDB construit le DDL a partir du frame, pas d'une colonne en dur :
    # ajouter une metrique au scoring n'exige aucune migration.
    conn.register("retention_schema", scored.head(0))
    conn.execute("create table main_gold.mart_retention as select * from retention_schema")


def _write_retention(
    conn,
    frame: pd.DataFrame,
    *,
    tenant_id: str | None = None,
) -> None:
    """Ecrit les scores dans `mart_retention`.

    Sans `tenant_id` : remplacement integral (tous les tenants).
    Avec : remplacement du seul tenant concerne, les autres lignes sont
    conservees.
    """

    if frame.empty:
        return

    _ensure_retention_table(conn, frame)

    if tenant_id is None:
        conn.execute("delete from main_gold.mart_retention")
    else:
        conn.execute(
            "delete from main_gold.mart_retention where tenant_id = ?", [tenant_id]
        )

    conn.register("scores_a_ecrire", frame)
    conn.execute("insert into main_gold.mart_retention select * from scores_a_ecrire")


def score_tenant(
    tenant_id: str,
    *,
    duckdb_path: str | Path | None = None,
    persist: bool = True,
) -> pd.DataFrame:
    """Score un tenant depuis `main_gold.mart_portfolio`."""

    from pipeline.config import DUCKDB_FILE

    config = load_config(tenant_id)
    path = str(duckdb_path or DUCKDB_FILE)
    with duckdb.connect(path) as conn:
        frame = conn.execute(
            "select * from main_gold.mart_portfolio where tenant_id = ?",
            [tenant_id],
        ).fetch_df()
    scored = score_frame(frame, config)
    if persist and not scored.empty:
        with duckdb.connect(path) as conn:
            _write_retention(conn, scored, tenant_id=tenant_id)
    return scored


def score_all_tenants(
    *,
    duckdb_path: str | Path | None = None,
    persist: bool = True,
) -> pd.DataFrame:
    """Score tous les tenants actifs et écrit une seule table `mart_retention`."""

    frames = []
    echecs: list[tuple[str, str]] = []
    for tenant_id in tenant_ids():
        try:
            frames.append(score_tenant(tenant_id, duckdb_path=duckdb_path, persist=False))
        except Exception as exc:
            # On ne peut pas laisser passer silencieusement : c'est exactement
            # ce qui a rendu le diagnostic du KeyError 'min_score' impossible.
            echecs.append((tenant_id, f"{type(exc).__name__}: {exc}"))
            continue

    for tenant_id, message in echecs:
        print(f"    !!!  tenant {tenant_id} ignore : {message}")

    if not frames:
        return pd.DataFrame()
    result = pd.concat(frames, ignore_index=True)
    if persist:
        from pipeline.config import DUCKDB_FILE

        path = str(duckdb_path or DUCKDB_FILE)
        with duckdb.connect(path) as conn:
            _write_retention(conn, result)
    return result
