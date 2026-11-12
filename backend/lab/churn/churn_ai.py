"""Prédiction IA du churn : modèle supervisé entraîné sur les silences observés.

Pourquoi un nouveau modèle
--------------------------
`churn_model.pkl` (RandomForest sur recency/frequency/monetary) a été entraîné
par `training_data.py` sur un label **dérivé de l'heuristique elle-même**
(`churn_probability >= 60`). Il reproduit la règle, il ne prédit rien.

Ce module entraîne un modèle sur un **fait observé** : les silences réels entre
deux publications de la même organisation, issues des mêmes sources que la vue
`client_activities` (publications_archive, tenders_archive, publications,
tenders actifs).

Cible (landmarking)
-------------------
Pour un instantané pris à `t` jours de silence, le label est :

    1 si l'organisation sera encore silencieuse 180 jours plus tard
    0 sinon  (elle se réactive avant l'horizon)

C'est une probabilité de churn **prospective** : à `t = 180` la question porte
sur `t + 180`, pas sur le seuil déjà franchi.

Étiquetage et censoring
-----------------------
* Lacunes closes (suivies d'une publication) : issue connue, tout instantané
  est étiqueté.
* Lacunes en cours : étiquetées 1 seulement si le silence observé dépasse
  déjà `t + 180` (l'issue est alors définitivement tranchée) ; sinon
  l'échantillon est écarté (issue inconnue).

Protocoles de validation (voir `validate_churn_ia.py`)
------------------------------------------------------
* Validation croisée **groupée** par organisation (5 split train/test, comptes
  disjoints) : mesure la généralisation à un compte jamais vu.
* Split **temporel** : entraînement sur les instantanés antérieurs au
  75e centile des dates, test au-delà — reproduit le déploiement réel.
* Baselines : règle « jours de silence seule » et taux de base (prévalence),
  plus une régression logistique comme comparateur linéaire.
"""

import os
from datetime import date

import numpy as np
import pandas as pd
from sqlalchemy import text

from app.database import engine
from client_score import PRIX_AO_TTC, PRIX_OFFRE_TTC

# Features exposées au modèle et à l'explicabilité.
FEATURES = [
    "jours_silence",
    "publications_12m",
    "tendance_activite",
    "part_ao",
    "anciennete_jours",
    "nb_gaps_precedents",
    "gap_median_precedent",
    "valeur_12m",
    "jours_depuis_contact",
    "touches_90j",
    "taux_reponse",
]

# Libellés métier affichés dans l'explicabilité.
LIBELLES = {
    "jours_silence": "Jours d'inactivité",
    "publications_12m": "Volume d'activité sur 12 mois",
    "tendance_activite": "Tendance d'activité (6m vs 6m précédents)",
    "part_ao": "Dépendance aux appels d'offres",
    "anciennete_jours": "Ancienneté de la relation",
    "nb_gaps_precedents": "Habitude de silence",
    "gap_median_precedent": "Durée habituelle des silences",
    "valeur_12m": "Valeur commerciale estimée (12 mois)",
    "jours_depuis_contact": "Dernier contact CRM",
    "touches_90j": "Sollicitations récentes (90 j)",
    "taux_reponse": "Réactivité aux sollicitations",
}

HORIZON_JOURS = 180
PAS_JOURS = 30
MODEL_PATH = os.path.join(os.path.dirname(__file__), "churn_model_ia.pkl")

# Valeur neutre utilisée quand une feature manque à la prédiction.
_NEUTRE = {
    "jours_silence": 0,
    "tendance_activite": 1.0,
    "part_ao": 0.5,
    "nb_gaps_precedents": 0,
    "gap_median_precedent": 0.0,
    "touches_90j": 0,
    "taux_reponse": 0.0,
    "jours_depuis_contact": 9999,
}

# Mêmes sources que la vue SQL `client_activities`.
_EVENEMENTS_SQL = """
    SELECT lower(trim(nom_entreprise)) AS nom,
           date_publication_date AS jour,
           trim(titre) AS titre,
           0 AS est_ao
    FROM publications_archive
    WHERE date_publication_date IS NOT NULL
      AND nom_entreprise IS NOT NULL
    UNION ALL
    SELECT lower(trim(organisation)),
           date_publication_date,
           trim(titre),
           1
    FROM tenders_archive
    WHERE date_publication_date IS NOT NULL
      AND organisation IS NOT NULL
    UNION ALL
    SELECT lower(trim(nom_entreprise)),
           date_publication_date,
           trim(titre),
           0
    FROM publications
    WHERE date_publication_date IS NOT NULL
      AND nom_entreprise IS NOT NULL
    UNION ALL
    SELECT lower(trim(organization)),
           created_at::date,
           trim(title),
           1
    FROM tenders
    WHERE created_at IS NOT NULL
      AND organization IS NOT NULL
"""

_CACHE_EVENEMENTS = None
_CACHE_ACTIONS = None


# ============================================================================
# Chargement des données
# ============================================================================
def normaliser_nom(nom):
    """Clé de rapprochement alignée sur la vue `client_activities`."""

    cle = str(nom).strip().lower()

    if "fekola" in cle:
        return "mine fekola"

    return cle


def charger_evenements(refresh=False):
    """Journal chronologique des publications, une ligne par fait observé."""

    global _CACHE_EVENEMENTS

    if _CACHE_EVENEMENTS is not None and not refresh:
        return _CACHE_EVENEMENTS

    df = pd.read_sql(text(_EVENEMENTS_SQL), engine)

    df["cle"] = df["nom"].map(normaliser_nom)
    df["jour"] = pd.to_datetime(df["jour"])
    df = df.dropna(subset=["cle", "jour"])

    # Doublons exacts (même organisation, même titre, même jour).
    df = df.drop_duplicates(subset=["cle", "titre", "jour"], keep="first")

    df = df[["cle", "jour", "est_ao"]].sort_values(["cle", "jour"])
    df = df.reset_index(drop=True)

    _CACHE_EVENEMENTS = df

    return df


def charger_actions(refresh=False):
    """Actions CRM (date, réponse positive ou non), une ligne par action."""

    global _CACHE_ACTIONS

    if _CACHE_ACTIONS is not None and not refresh:
        return _CACHE_ACTIONS

    actions = pd.read_sql(
        text(
            """
            SELECT organisation, action_date, result
            FROM client_reactivation_history
            """
        ),
        engine,
    )

    if actions.empty:
        actions = pd.DataFrame(columns=["cle", "jour", "reponse"])
    else:
        actions["cle"] = actions["organisation"].map(normaliser_nom)
        actions["jour"] = pd.to_datetime(actions["action_date"])
        actions["reponse"] = (
            actions["result"].fillna("") == "Réponse positive"
        ).astype(int)
        actions = actions[["cle", "jour", "reponse"]].dropna()
        actions = actions.sort_values("cle").reset_index(drop=True)

    _CACHE_ACTIONS = actions

    return actions


def clear_cache():
    """Invalide les caches (tests, rafraîchissement après écriture CRM)."""

    global _CACHE_EVENEMENTS, _CACHE_ACTIONS

    _CACHE_EVENEMENTS = None
    _CACHE_ACTIONS = None


# ============================================================================
# Features d'un instantané
# ============================================================================
def _features_historique(evenements, actions, ref):
    """Features calculées à la date `ref`, uniquement à partir de faits
    antérieurs ou strictement égaux à `ref` (aucune fuite temporelle)."""

    avant = evenements[evenements["jour"] <= ref]

    if avant.empty:
        return None

    dernier = avant["jour"].iloc[-1]
    silence = int((ref - dernier).days)

    sur_12m = avant[avant["jour"] > ref - pd.Timedelta(days=365)]
    sur_6m = avant[avant["jour"] > ref - pd.Timedelta(days=180)]
    sur_prec_6m = avant[
        (avant["jour"] > ref - pd.Timedelta(days=360))
        & (avant["jour"] <= ref - pd.Timedelta(days=180))
    ]

    n_12m = int(len(sur_12m))
    n_6m = int(len(sur_6m))
    n_prec_6m = int(len(sur_prec_6m))

    # Tendance : activité des 6 derniers mois vs les 6 mois précédents,
    # lissée (+1/+1) pour éviter la division par zéro sur les comptes neufs.
    tendance = float(np.clip((n_6m + 1) / (n_prec_6m + 1), 0.0, 3.0))

    part_ao = float(sur_12m["est_ao"].mean()) if n_12m else 0.5

    anciennete = int((ref - avant["jour"].iloc[0]).days)

    n_ao_12m = int(sur_12m["est_ao"].sum())
    n_jobs_12m = n_12m - n_ao_12m
    valeur = int(n_jobs_12m * PRIX_OFFRE_TTC + n_ao_12m * PRIX_AO_TTC)

    # CRM : agrégé par rapport à `ref`, seules les actions déjà passées
    # sont visibles (sinon fuite temporelle sur un instantané historique).
    avant_actions = actions[actions["jour"] <= ref] if len(actions) else actions

    if len(avant_actions) == 0:
        jours_depuis_contact = 9999
        touches_90j = 0
        taux_reponse = 0.0
    else:
        derniere_action = avant_actions["jour"].max()
        jours_depuis_contact = int((ref - derniere_action).days)
        touches_90j = int(
            ((ref - avant_actions["jour"]).dt.days <= 90).sum()
        )
        taux_reponse = float(avant_actions["reponse"].mean())

    # Historique des lacunes strictement antérieures à `ref`.
    gaps = avant["jour"].diff().dt.days.dropna()
    precedents = gaps.iloc[:-1]  # exclut la lacune en cours

    if len(precedents):
        nb_gaps = int(len(precedents))
        gap_median = float(precedents.median())
    else:
        nb_gaps = 0
        gap_median = 0.0

    return {
        "jours_silence": silence,
        "publications_12m": n_12m,
        "tendance_activite": tendance,
        "part_ao": part_ao,
        "anciennete_jours": anciennete,
        "nb_gaps_precedents": nb_gaps,
        "gap_median_precedent": gap_median,
        "valeur_12m": valeur,
        "jours_depuis_contact": jours_depuis_contact,
        "touches_90j": touches_90j,
        "taux_reponse": taux_reponse,
    }


# ============================================================================
# Jeu d'entraînement
# ============================================================================
def build_training_set():
    """Construit (features, label) sur les lacunes observées + censoring.

    Retourne un DataFrame FEATURES + [churn, organisation, ref].
    `ref` est la date de l'instantané, utilisée pour le split temporel.
    """

    evenements = charger_evenements()
    actions = charger_actions()

    par_org = {cle: g for cle, g in evenements.groupby("cle", sort=False)}
    actions_par_org = {
        cle: g for cle, g in actions.groupby("cle", sort=False)
    } if len(actions) else {}

    aujourdhui = pd.Timestamp(date.today())
    lignes = []

    for cle, groupe in par_org.items():
        groupe = groupe.sort_values("jour").reset_index(drop=True)
        act = actions_par_org.get(cle)
        if act is None:
            act = pd.DataFrame(columns=["cle", "jour", "reponse"])

        n = len(groupe)

        # --- Lacunes closes : la fin est connue, tout instantané est étiqueté.
        for i in range(n - 1):
            debut = groupe.loc[i, "jour"]
            fin = groupe.loc[i + 1, "jour"]
            duree = int((fin - debut).days)

            if duree <= 0:
                continue

            for t in range(PAS_JOURS, min(duree, HORIZON_JOURS) + 1, PAS_JOURS):
                ref = debut + pd.Timedelta(days=t)
                feats = _features_historique(groupe, act, ref)
                if feats is None:
                    continue

                label = 1 if (duree - t) > HORIZON_JOURS else 0
                lignes.append((cle, ref, feats, label, "lacune close"))

        # --- Lacune en cours (censoring) : étiquetée 1 seulement si le
        # silence observé tranchait déjà l'issue 180 jours plus tard.
        dernier = groupe.loc[n - 1, "jour"]
        silence_en_cours = int((aujourdhui - dernier).days)

        for t in range(PAS_JOURS, min(silence_en_cours, HORIZON_JOURS) + 1, PAS_JOURS):
            if (silence_en_cours - t) <= HORIZON_JOURS:
                continue  # issue inconnue, on écarte

            ref = dernier + pd.Timedelta(days=t)
            feats = _features_historique(groupe, act, ref)
            if feats is None:
                continue
            lignes.append((cle, ref, feats, 1, "silence en cours"))

    records = []
    for cle, ref, feats, label, source in lignes:
        record = dict(feats)
        record["churn"] = label
        record["organisation"] = cle
        record["ref"] = ref
        record["source"] = source
        records.append(record)

    df = pd.DataFrame(records)

    if df.empty:
        return df

    return df[
        FEATURES + ["churn", "organisation", "ref", "source"]
    ].sort_values("ref")


# ============================================================================
# Entraînement et validation
# ============================================================================
def _metriques(y_true, proba, seuil=0.5):
    from sklearn.metrics import (
        accuracy_score,
        average_precision_score,
        brier_score_loss,
        f1_score,
        precision_score,
        recall_score,
        roc_auc_score,
    )

    y_true = np.asarray(y_true)
    proba = np.asarray(proba, dtype=float)
    pred = (proba >= seuil).astype(int)

    unique = np.unique(y_true)

    return {
        "accuracy": round(float(accuracy_score(y_true, pred)), 4),
        "precision": round(float(precision_score(y_true, pred, zero_division=0)), 4),
        "recall": round(float(recall_score(y_true, pred, zero_division=0)), 4),
        "f1": round(float(f1_score(y_true, pred, zero_division=0)), 4),
        "auc": round(float(roc_auc_score(y_true, proba)), 4) if len(unique) > 1 else None,
        "pr_auc": round(float(average_precision_score(y_true, proba)), 4) if 1 in unique else None,
        "brier": round(float(brier_score_loss(y_true, proba)), 4),
        "effectif": int(len(y_true)),
        "taux_positifs": round(float(np.mean(y_true)), 4),
    }


def _nouveau_modele():
    from sklearn.ensemble import RandomForestClassifier

    return RandomForestClassifier(
        n_estimators=300,
        max_depth=10,
        min_samples_leaf=10,
        class_weight="balanced_subsample",
        random_state=42,
        n_jobs=-1,
    )


def _logistique():
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler

    return make_pipeline(
        StandardScaler(),
        LogisticRegression(max_iter=1000, class_weight="balanced", random_state=42),
    )


def _moyenne(folds):
    """Moyenne (et écart-type de l'AUC) sur les plis d'une validation croisée."""

    cles = ["accuracy", "precision", "recall", "f1", "auc", "pr_auc", "brier"]
    out = {}

    for cle in cles:
        vals = [f[cle] for f in folds if f.get(cle) is not None]
        out[cle] = round(float(np.mean(vals)), 4) if vals else None

    aucs = [f["auc"] for f in folds if f.get("auc") is not None]
    out["auc_ecart_type"] = round(float(np.std(aucs)), 4) if aucs else None
    out["plis"] = len(folds)

    return out


def _validation_croisee_groupes(df):
    """5 splits train/test à comptes disjoints (aucun compte dans les deux)."""

    from sklearn.model_selection import GroupShuffleSplit

    X = df[FEATURES]
    y = df["churn"].to_numpy()
    groupes = df["organisation"].to_numpy()

    gss = GroupShuffleSplit(n_splits=5, test_size=0.25, random_state=42)

    folds_rf, folds_lr = [], []

    for train_idx, test_idx in gss.split(X, y, groups=groupes):
        if len(np.unique(y[train_idx])) < 2 or len(np.unique(y[test_idx])) < 2:
            continue

        rf = _nouveau_modele()
        rf.fit(X.iloc[train_idx], y[train_idx])
        folds_rf.append(_metriques(y[test_idx], rf.predict_proba(X.iloc[test_idx])[:, 1]))

        lr = _logistique()
        lr.fit(X.iloc[train_idx], y[train_idx])
        folds_lr.append(_metriques(y[test_idx], lr.predict_proba(X.iloc[test_idx])[:, 1]))

    return _moyenne(folds_rf), _moyenne(folds_lr)


def _validation_temporelle(df):
    """Entraînement sur le passé, test sur le futur (75e centile des dates)."""

    from sklearn.metrics import average_precision_score, roc_auc_score

    cutoff = df["ref"].quantile(0.75)

    train = df[df["ref"] < cutoff]
    test = df[df["ref"] >= cutoff]

    if (
        len(train) < 200
        or len(test) < 50
        or len(np.unique(train["churn"])) < 2
        or len(np.unique(test["churn"])) < 2
    ):
        return None, None, None

    rf = _nouveau_modele()
    rf.fit(train[FEATURES], train["churn"])
    proba = rf.predict_proba(test[FEATURES])[:, 1]
    metriques = _metriques(test["churn"], proba)

    # Baselines sur le même jeu de test, mesurées à armes égales.
    auc_silence = round(
        float(roc_auc_score(test["churn"], test["jours_silence"])), 4
    )
    pr_silence = round(
        float(average_precision_score(test["churn"], test["jours_silence"])), 4
    )

    p_base = float(train["churn"].mean())
    brier_base = round(float(np.mean((p_base - test["churn"].to_numpy()) ** 2)), 4)

    # Calibration : probabilité prédite moyenne vs taux observé, par classe.
    calibration = []
    bornes = [0.0, 0.2, 0.4, 0.6, 0.8, 1.0]
    for i in range(len(bornes) - 1):
        masque = (proba >= bornes[i]) & (
            proba < bornes[i + 1] if i < len(bornes) - 2 else proba <= bornes[i + 1]
        )
        if not masque.any():
            continue
        calibration.append(
            {
                "intervalle": f"{bornes[i]:.0%}-{bornes[i + 1]:.0%}",
                "prob_moyenne": round(float(proba[masque].mean()), 3),
                "taux_observe": round(float(np.asarray(test["churn"])[masque].mean()), 3),
                "effectif": int(masque.sum()),
            }
        )

    detail = {
        "metriques": metriques,
        "cutoff": str(pd.Timestamp(cutoff).date()),
        "baselines": {
            "auc_silence_seul": auc_silence,
            "pr_auc_silence_seul": pr_silence,
            "brier_prevalence": brier_base,
            "prevalence_entrainement": round(p_base, 4),
        },
        "calibration": calibration,
    }

    return detail, rf, test


def _probabilites_oof(df):
    """Prédiction out-of-fold : chaque instantané est prédit par un modèle
    qui n'a jamais vu son organisation (GroupKFold, plis disjoints)."""

    from sklearn.model_selection import GroupKFold

    X = df[FEATURES]
    y = df["churn"].to_numpy()
    groupes = df["organisation"].to_numpy()

    oof = np.zeros(len(df))

    gkf = GroupKFold(n_splits=5, shuffle=True, random_state=42)
    for train_idx, test_idx in gkf.split(X, y, groups=groupes):
        modele = _nouveau_modele()
        modele.fit(X.iloc[train_idx], y[train_idx])
        oof[test_idx] = modele.predict_proba(X.iloc[test_idx])[:, 1]

    return oof


def _table_calibration(probas, y, bornes=None):
    """Probabilité prédite moyenne vs taux observé, par intervalle."""

    bornes = bornes or [0.0, 0.2, 0.4, 0.6, 0.8, 1.0]
    probas = np.asarray(probas, dtype=float)
    y = np.asarray(y)

    table = []
    for i in range(len(bornes) - 1):
        masque = (probas >= bornes[i]) & (
            probas < bornes[i + 1] if i < len(bornes) - 2 else probas <= bornes[i + 1]
        )
        if not masque.any():
            continue
        table.append(
            {
                "intervalle": f"{bornes[i]:.0%}-{bornes[i + 1]:.0%}",
                "prob_moyenne": round(float(probas[masque].mean()), 3),
                "taux_observe": round(float(y[masque].mean()), 3),
                "effectif": int(masque.sum()),
            }
        )
    return table


def _ajuster_calibration(probas, y):
    """Calibration isotonique : une probabilité annoncée à 90 % doit
    correspondre à ≈ 90 % d'observations. Ajustée sur les prédictions
    out-of-fold (aucun instantané vu pendant son entraînement)."""

    from sklearn.isotonic import IsotonicRegression

    iso = IsotonicRegression(out_of_bounds="clip", y_min=0.0, y_max=1.0)
    iso.fit(np.asarray(probas, dtype=float), np.asarray(y))

    return iso


def entrainer_et_valider(force=True):
    """Construit le jeu, valide selon les deux protocoles, entraîne, sauvegarde.

    Retourne (bundle, rapport).
    """

    if not force and os.path.exists(MODEL_PATH):
        return load_model(), None

    import joblib

    df = build_training_set()

    if len(df) < 500 or df["churn"].nunique() < 2:
        raise RuntimeError(
            f"Jeu d'entraînement insuffisant : {len(df)} lignes, "
            f"{df['churn'].nunique()} classe(s)."
        )

    group_cv, group_cv_lr = _validation_croisee_groupes(df)
    temporel, _, _ = _validation_temporelle(df)

    # Calibration : prédictions out-of-fold (comptes disjoints) puis
    # correction isotonique appliquée à toute prédiction servie.
    oof = _probabilites_oof(df)
    metriques_oof_brut = _metriques(df["churn"], oof)
    calibration_iso = _ajuster_calibration(oof, df["churn"])
    oof_cal = calibration_iso.predict(oof)
    metriques_oof_calibre = _metriques(df["churn"], oof_cal)
    table_oof = _table_calibration(oof_cal, df["churn"])

    # Modèle final : entraîné sur la totalité du jeu.
    model = _nouveau_modele()
    model.fit(df[FEATURES], df["churn"])

    importances = sorted(
        (
            {
                "feature": f,
                "libelle": LIBELLES[f],
                "part": round(float(p), 4),
            }
            for f, p in zip(FEATURES, model.feature_importances_)
        ),
        key=lambda d: d["part"],
        reverse=True,
    )

    metriques = {
        "group_cv": group_cv,
        "logistique_group_cv": group_cv_lr,
        "temporel": temporel,
        "oof_brut": metriques_oof_brut,
        "oof_calibre": metriques_oof_calibre,
        "table_calibration": table_oof,
        "echantillons": int(len(df)),
        "positifs": int(df["churn"].sum()),
        "taux_positifs": round(float(df["churn"].mean()), 4),
        "organisations": int(df["organisation"].nunique()),
        "positifs_par_source": {
            str(k): int(v)
            for k, v in df.groupby("source")["churn"].sum().items()
        },
        "instantanes_par_source": {
            str(k): int(v)
            for k, v in df["source"].value_counts().items()
        },
        "features": FEATURES,
        "libelles": LIBELLES,
        "importances": importances,
        "entraine_le": str(date.today()),
        "horizon_jours": HORIZON_JOURS,
        "protocole": (
            "Validation croisée groupée (5 splits, comptes disjoints) "
            "+ split temporel (75e centile des dates) + baselines "
            "+ calibration isotonique sur prédictions out-of-fold."
        ),
    }

    bundle = {
        "model": model,
        "metriques": metriques,
        "mediane": df[FEATURES].median().to_dict(),
        "calibration": calibration_iso,
    }

    joblib.dump(bundle, MODEL_PATH)

    return bundle, metriques


def train_model(force=False):
    """Entraîne (si nécessaire) et retourne le bundle chargé."""

    bundle, _ = entrainer_et_valider(force=force)

    return bundle


def load_model():
    """Charge le modèle ; entraîne au premier appel si absent."""

    import joblib

    if not os.path.exists(MODEL_PATH):
        return train_model(force=True)

    return joblib.load(MODEL_PATH)


# ============================================================================
# Prédiction
# ============================================================================
def _vecteur(features):
    return pd.DataFrame(
        [{f: features.get(f, _NEUTRE.get(f, 0)) for f in FEATURES}]
    )[FEATURES]


# Nombre de permutations pour l'estimation des valeurs de Shapley.
# Toutes les lignes d'itération sont évaluées en un seul appel par lot :
# 1 appel predict_proba sur ~350 lignes, quelques dizaines de millisecondes.
_PERMUTATIONS = 32


def _valeurs_shapley(model, calibration, compte, medians):
    """Valeurs de Shapley estimées par échantillonnage de permutations.

    On part du « compte médian » (fond de la distribution d'entraînement) et
    on remplace les features une à une, dans un ordre aléatoire, par les
    valeurs réelles du compte. La variation de probabilité à chaque étape est
    la contribution marginale de cette feature ; la moyenne sur les
    permutations est sa valeur de Shapley. Propriété d'additivité exacte :

        somme des contributions = P(compte) - P(compte médian)

    C'est l'estimateur classique (perturbation) sans dépendance de
    l'implémentation SHAP, reproductible à l'identique à chaque appel
    (graine fixe). L'évaluation est vectorisée : toutes les lignes de toutes
    les permutations partagent un unique appel `predict_proba`.
    """

    colonnes = compte.columns.tolist()
    fond = np.array([float(medians.get(f, _NEUTRE.get(f, 0))) for f in colonnes])
    reel = compte.to_numpy()[0].astype(float)
    n = len(colonnes)

    rng = np.random.default_rng(42)
    permutations = np.array([rng.permutation(n) for _ in range(_PERMUTATIONS)])

    # Ligne 0 = compte médian ; ensuite, pour chaque permutation p et chaque
    # étape k, la ligne « fond avec les k premières features de la permutation
    # remplacées par les valeurs réelles ».
    lignes = [fond.copy()]
    index = {}
    for p in range(_PERMUTATIONS):
        for k in range(1, n + 1):
            vecteur = fond.copy()
            remplacees = permutations[p, :k]
            vecteur[remplacees] = reel[remplacees]
            index[(p, k)] = len(lignes)
            lignes.append(vecteur)

    matrice = np.vstack(lignes)
    # DataFrame pour rester aligné sur les noms de features du modèle.
    entree = pd.DataFrame(matrice, columns=colonnes)
    probas = _calibrer_vecteur(
        model.predict_proba(entree)[:, 1].astype(float), calibration
    )

    reference = float(probas[0])
    final = float(probas[index[(0, n)]])

    accum = np.zeros(n)
    for p in range(_PERMUTATIONS):
        precedent = reference
        for k in range(1, n + 1):
            valence = float(probas[index[(p, k)]])
            accum[permutations[p, k - 1]] += valence - precedent
            precedent = valence

    contributions = accum / _PERMUTATIONS

    return reference, final, contributions


def _calibrer_vecteur(probas, calibration):
    """Calibration isotonique vectorisée (tableau de probabilités)."""

    if calibration is None:
        return np.asarray(probas, dtype=float)

    return np.clip(calibration.predict(np.asarray(probas, dtype=float)), 0.0, 1.0)


def predire_churn(features, bundle=None):
    """Probabilité de churn + confiance + contributions par facteur.

    Les contributions sont des **valeurs de Shapley** (estimation par
    permutation depuis le compte médian) : elles s'additionnent exactement à
    `P(compte) - P(compte médian)`. Contribution positive = le facteur
    augmente le risque de churn.
    """

    if bundle is None:
        bundle = load_model()

    model = bundle["model"]
    medians = bundle["mediane"]
    calibration = bundle.get("calibration")

    X = _vecteur(features)

    reference, proba, shapley = _valeurs_shapley(
        model, calibration, X, medians
    )

    # Accord des arbres : dispersion des prédictions individuelles.
    # (les arbres sont entraînés sur des tableaux numpy, d'où `.to_numpy()`)
    lignes = X.to_numpy()
    votes = np.array(
        [arbre.predict_proba(lignes)[0, 1] for arbre in model.estimators_]
    )
    ecart = float(votes.std())
    confiance = float(np.clip(1.0 - 2.0 * ecart, 0.0, 1.0))

    contributions = [
        {
            "feature": feature,
            "libelle": LIBELLES[feature],
            "valeur": _valeur_lisible(feature, X.iloc[0][feature]),
            "contribution": round(float(delta) * 100, 1),
        }
        for feature, delta in zip(FEATURES, shapley)
    ]
    contributions.sort(key=lambda c: abs(c["contribution"]), reverse=True)

    return {
        "probabilite": int(round(proba * 100)),
        "probabilite_compte_median": int(round(reference * 100)),
        "confiance": int(round(confiance * 100)),
        "niveau_confiance": _niveau_confiance(confiance),
        "facteurs": contributions,
        "metriques_modele": bundle["metriques"],
    }


def _valeur_lisible(feature, valeur):
    valeur = float(valeur)

    if feature in ("jours_silence", "anciennete_jours", "jours_depuis_contact"):
        if valeur >= 9999:
            return "aucun contact"
        return f"{int(valeur)} j"
    if feature == "valeur_12m":
        return f"{int(valeur):,}".replace(",", " ") + " FCFA"
    if feature == "part_ao":
        return f"{valeur * 100:.0f} %"
    if feature == "tendance_activite":
        return f"x{valeur:.2f}"
    if feature == "taux_reponse":
        return f"{valeur * 100:.0f} %"
    return f"{valeur:g}"


def _niveau_confiance(confiance):
    if confiance >= 0.75:
        return "Élevée"
    if confiance >= 0.5:
        return "Moyenne"
    return "Faible"


# ============================================================================
# Features d'un compte pour la fiche client
# ============================================================================
def features_du_compte(organisation):
    """Features du compte à l'instant T (silence en cours)."""

    cle = normaliser_nom(organisation)

    evenements = charger_evenements()
    groupe = evenements[evenements["cle"] == cle]

    if groupe.empty:
        # Recherche tolérante : variante d'orthographe.
        proches = evenements[
            evenements["cle"].str.contains(cle, regex=False, na=False)
        ]
        if proches.empty:
            return None
        groupe = proches
        cle = groupe["cle"].iloc[0]

    actions = charger_actions()
    act = actions[actions["cle"] == cle] if len(actions) else actions

    groupe = groupe.sort_values("jour").reset_index(drop=True)
    ref = pd.Timestamp(date.today())

    feats = _features_historique(groupe, act, ref)

    return feats
