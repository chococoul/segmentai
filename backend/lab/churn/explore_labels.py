"""Exploration : peut-on dériver des labels métier réels des lacunes de publication ?

Réponds à quatre questions, sans rien écrire en base :

  1. Les données sont-elles propres (doublons, dates, couverture) ?
  2. Quelle est la structure des silences (clos vs en cours) ?
  3. Chaque label métier proposé est-il *observable*, et avec quel effectif ?
  4. Quelles features sont calculables sans fuite temporelle ?

Un label n'est retenu que s'il est observable sur les données présentes.
"""

import numpy as np
import pandas as pd

from sqlalchemy import text

from app.database import engine

pd.set_option("display.width", 200)

HORIZONS = (30, 90, 180, 365)


def section(titre):
    print("\n" + "=" * 78)
    print(titre)
    print("=" * 78)


def charger():
    jobs = pd.read_sql(
        text(
            """
            SELECT id, reference_id, titre, nom_entreprise AS nom,
                   date_publication_date AS jour, secteur
            FROM publications_archive
            WHERE date_publication_date IS NOT NULL
            """
        ),
        engine,
    )
    jobs["nature"] = "job"

    ao = pd.read_sql(
        text(
            """
            SELECT id, reference_id, titre, organisation AS nom,
                   date_publication_date AS jour, NULL AS secteur
            FROM tenders_archive
            WHERE date_publication_date IS NOT NULL
            """
        ),
        engine,
    )
    ao["nature"] = "ao"

    df = pd.concat([jobs, ao], ignore_index=True)
    df["jour"] = pd.to_datetime(df["jour"])
    df["cle"] = df["nom"].astype(str).str.strip().str.lower()

    return df


def main():
    raw = charger()

    # ---------------------------------------------------------------- 1. Propreté
    section("1. PROPRETE DES DONNEES")

    print(f"lignes brutes            : {len(raw)}")
    print(f"reference_id non nuls    : {raw['reference_id'].notna().sum()}")
    print(
        "reference_id en double   : "
        f"{raw['reference_id'].dropna().duplicated().sum()}"
    )

    # Doublon exact métier : même organisation, même titre, même date.
    doublons = raw.duplicated(subset=["cle", "titre", "jour"], keep="first")
    print(f"doublons org+titre+date  : {int(doublons.sum())}")

    df = raw[~doublons].copy()
    print(f"apres dedoublonnage      : {len(df)}")

    print(f"organisations            : {df['cle'].nunique()}")
    print(f"perimetre dates          : {df['jour'].min().date()} -> {df['jour'].max().date()}")

    print("\nrepartition jobs / AO :")
    print(df["nature"].value_counts().to_string())

    # Combien d'organisations ont assez de publications pour former un gap ?
    par_org = df.groupby("cle").size()
    print("\norganisations par volume de publications :")
    print(
        pd.cut(
            par_org,
            bins=[0, 1, 2, 4, 9, 24, 10**6],
            labels=["1", "2", "3-4", "5-9", "10-24", "25+"],
        )
        .value_counts()
        .sort_index()
        .to_string()
    )
    print(f"orgs avec >= 2 publications (gap possible) : {(par_org >= 2).sum()}")
    print(f"orgs avec >= 3 publications                : {(par_org >= 3).sum()}")

    # ------------------------------------------------------- 2. Structure des gaps
    section("2. STRUCTURE DES SILENCES")

    df = df.sort_values(["cle", "jour"])
    df["precedente"] = df.groupby("cle")["jour"].shift(1)
    df["gap"] = (df["jour"] - df["precedente"]).dt.days

    gaps = df[df["gap"].notna()].copy()
    gaps["gap"] = gaps["gap"].astype(int)

    # Une lacune "close" est suivie d'une publication. La dernière lacune de
    # chaque organisation est "en cours" (censoring) : issue inconnue.
    idx_dernier = df.groupby("cle").tail(1).index
    gaps["en_cours"] = gaps.index.isin(idx_dernier)

    print(f"gaps au total            : {len(gaps)}")
    print(f"gaps clos                : {int((~gaps['en_cours']).sum())}")
    print(f"gaps en cours (censoring) : {int(gaps['en_cours'].sum())}")

    print("\nduree des gaps clos :")
    clos = gaps.loc[~gaps["en_cours"], "gap"]
    print(
        pd.cut(
            clos,
            bins=[0, 7, 30, 89, 179, 364, 729, 10**6],
            labels=["1-7j", "8-30j", "31-89j", "90-179j", "180-364j", "365-729j", "730j+"],
        )
        .value_counts()
        .sort_index()
        .to_string()
    )
    print(f"mediane : {clos.median():.0f} j | moyenne : {clos.mean():.0f} j")

    sil_en_cours = gaps.loc[gaps["en_cours"], "gap"]
    print("\nsilences en cours actuels :")
    print(
        pd.cut(
            sil_en_cours,
            bins=[0, 30, 89, 179, 364, 10**6],
            labels=["<=30j", "31-89j", "90-179j", "180-364j", "365j+"],
        )
        .value_counts()
        .sort_index()
        .to_string()
    )

    # --------------------------------------------------- 3. Observabilité labels
    section("3. OBSERVABILITE DES LABELS METIER PROPOSES")

    # Construit tous les instantanés (t jours de silence) et leur issue.
    instantanes = []

    for cle, groupe in df.groupby("cle", sort=False):
        dates = groupe["jour"].values
        n = len(dates)

        for i in range(n - 1):
            debut, fin = dates[i], dates[i + 1]
            duree = int((fin - debut) / np.timedelta64(1, "D"))
            for t in range(30, min(duree, 365) + 1, 30):
                ref = debut + np.timedelta64(t, "D")
                # Issue observée : la lacune se termine à `duree`.
                reactivite_dans_h = {
                    h: int((duree - t) <= h) for h in HORIZONS
                }
                instantanes.append(
                    {
                        "cle": cle,
                        "ref": ref,
                        "t": t,
                        "duree_finale": duree,
                        "en_cours": False,
                        **{f"resume_{h}": v for h, v in reactivite_dans_h.items()},
                    }
                )

        # Lacune en cours : on sait qu'aucune publication n'a eu lieu depuis.
        dernier = dates[-1]
        sil = int((np.datetime64("today") - dernier) / np.timedelta64(1, "D"))
        for t in range(30, min(sil, 365) + 1, 30):
            ref = dernier + np.timedelta64(t, "D")
            reste = sil - t
            ligne = {
                "cle": cle,
                "ref": ref,
                "t": t,
                "duree_finale": np.nan,
                "en_cours": True,
            }
            for h in HORIZONS:
                # Tranchable seulement si le silence observé dépasse déjà l'horizon.
                ligne[f"resume_{h}"] = 0 if reste > h else np.nan
            instantanes.append(ligne)

    snap = pd.DataFrame(instantanes)
    print(f"instantanes generes      : {len(snap)}")
    print(f"organisations couvertes  : {snap['cle'].nunique()}")

    print("\n-- Label A : 'se re-active dans H jours' (resume_H = 1) --")
    print(f"{'horizon':>10} {'labellises':>12} {'positifs':>10} {'positifs %':>11}")
    for h in HORIZONS:
        col = f"resume_{h}"
        serie = snap[col].dropna()
        pos = int(serie.sum())
        print(
            f"{h:>8}d {len(serie):>12} {pos:>10} "
            f"{(100 * pos / len(serie) if len(serie) else 0):>10.1f}%"
        )

    print("\n-- Label B : 'duree totale du silence >= H' (issue definitive) --")
    clos_snap = snap[~snap["en_cours"]]
    print(f"{'horizon':>10} {'labellises':>12} {'positifs':>10} {'positifs %':>11}")
    for h in HORIZONS:
        serie = clos_snap["duree_finale"].dropna()
        pos = int((serie >= h).sum())
        print(
            f"{h:>8}d {len(serie):>12} {pos:>10} "
            f"{(100 * pos / len(serie) if len(serie) else 0):>10.1f}%"
        )

    # ------------------------------------------- 4. Labels métier statiques
    section("4. LABELS METIER STATIQUES (observables sans prediction)")

    ref_today = pd.Timestamp.today().normalize()
    stats = df.groupby("cle").agg(
        n_pub=("jour", "count"),
        premiere=("jour", "min"),
        derniere=("jour", "max"),
        n_ao=("nature", lambda s: int((s == "ao").sum())),
    )
    stats["silence"] = (ref_today - stats["derniere"]).dt.days
    stats["anciennete"] = (stats["derniere"] - stats["premiere"]).dt.days

    fenetre_12m = ref_today - pd.Timedelta(days=365)
    fenetre_24m = ref_today - pd.Timedelta(days=730)
    n12 = df[df["jour"] > fenetre_12m].groupby("cle").size()
    n24 = df[(df["jour"] > fenetre_24m) & (df["jour"] <= fenetre_12m)].groupby("cle").size()
    stats["n_12m"] = n12.reindex(stats.index).fillna(0).astype(int)
    stats["n_prev12"] = n24.reindex(stats.index).fillna(0).astype(int)
    stats["croissance"] = (stats["n_12m"] + 1) / (stats["n_prev12"] + 1)

    # RFM simple pour le label dormant (définition métier existante).
    def rfm_recence(j):
        return 5 if j <= 30 else 4 if j <= 90 else 2 if j <= 180 else 1

    def rfm_freq(n):
        return 1 if n <= 5 else 2 if n <= 20 else 4 if n <= 100 else 5

    stats["rfm"] = (
        stats["silence"].apply(rfm_recence)
        + stats["n_pub"].apply(rfm_freq)
        + 3
    )

    labels = {
        "dormant (RFM>=9 et silence>=90j)": (stats["rfm"] >= 9) & (stats["silence"] >= 90),
        "silence durable (>=180j)": stats["silence"] >= 180,
        "silence durable (>=365j)": stats["silence"] >= 365,
        "forte croissance (x>=1.5 et n12>=5)": (stats["croissance"] >= 1.5)
        & (stats["n_12m"] >= 5),
        "en declin (x<=0.5 et n12_prec>=5)": (stats["croissance"] <= 0.5)
        & (stats["n_prev12"] >= 5),
        "reactive historiquement (gap clos >=90j)": pd.Series(
            False, index=stats.index
        ),
    }

    # "réactivé" : a déjà connu une lacune close >= 90j (donc revenu après un long silence)
    reac = (
        gaps[(~gaps["en_cours"]) & (gaps["gap"] >= 90)]
        .groupby("cle")
        .size()
    )
    labels["reactive historiquement (gap clos >=90j)"] = (
        stats.index.isin(reac.index)
    )

    total = len(stats)
    print(f"population : {total} organisations\n")
    print(f"{'label':>46} {'effectif':>9} {'%':>7}")
    for nom, masque in labels.items():
        m = pd.Series(masque, index=stats.index)
        n = int(m.sum())
        print(f"{nom:>46} {n:>9} {100 * n / total:>6.1f}%")

    # ------------------------------------------------------- 5. Features
    section("5. DISPONIBILITE DES FEATURES (sans fuite temporelle)")

    candidats = {
        "recence_silence": stats["silence"],
        "frequence_publications": stats["n_pub"],
        "volume_jobs_12m": stats["n_12m"],
        "volume_ao_total": stats["n_ao"],
        "part_ao": stats["n_ao"] / stats["n_pub"],
        "anciennete_jours": stats["anciennete"],
        "tendance_activite": stats["croissance"],
        "nb_gaps_precedents": gaps.groupby("cle").size().reindex(stats.index).fillna(0),
        "gap_median": gaps.groupby("cle")["gap"].median().reindex(stats.index),
        "jours_depuis_contact": None,  # CRM, quasi vide
    }

    print(f"{'feature':>26} {'non nuls':>10} {'couverture':>11} {'median':>12}")
    for nom, serie in candidats.items():
        if serie is None:
            continue
        s = pd.to_numeric(serie, errors="coerce")
        couv = 100 * s.notna().mean()
        med = f"{s.median():.2f}" if s.notna().any() else "-"
        print(f"{nom:>26} {int(s.notna().sum()):>10} {couv:>10.1f}% {med:>12}")

    # CRM : couverture réelle
    for table, col in (
        ("client_reactivation_history", "organisation"),
        ("client_notes", "organisation"),
        ("client_campaigns", "organisation"),
        ("client_loss_history", "organisation"),
    ):
        try:
            n = pd.read_sql(
                text(f"SELECT count(*) AS n, count(DISTINCT organisation) AS orgs FROM {table}"),
                engine,
            ).iloc[0]
            print(f"CRM {table:<32} {int(n['n']):>6} lignes / {int(n['orgs']):>4} orgs")
        except Exception as exc:  # noqa: BLE001
            print(f"CRM {table:<32} indisponible ({exc.__class__.__name__})")


if __name__ == "__main__":
    main()
