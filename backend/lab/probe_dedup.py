"""Sonde 8 : impact de chaque regle de dedoublonnage sur le journal."""

import pandas as pd

from sqlalchemy import text

from app.database import engine


def main():
    jobs = pd.read_sql(
        text(
            """
            SELECT reference_id, lower(trim(nom_entreprise)) AS cle,
                   trim(titre) AS titre, date_publication_date AS jour, 0 AS est_ao
            FROM publications_archive
            WHERE date_publication_date IS NOT NULL AND nom_entreprise IS NOT NULL
            """
        ),
        engine,
    )
    ao = pd.read_sql(
        text(
            """
            SELECT reference_id, lower(trim(organisation)) AS cle,
                   trim(titre) AS titre, date_publication_date AS jour, 1 AS est_ao
            FROM tenders_archive
            WHERE date_publication_date IS NOT NULL AND organisation IS NOT NULL
            """
        ),
        engine,
    )
    raw = pd.concat([jobs, ao], ignore_index=True)
    raw["jour"] = pd.to_datetime(raw["jour"])
    print(f"union brute                : {len(raw)}")
    print(f"  jobs / AO               : {len(jobs)} / {len(ao)}")
    print(f"reference_id nuls          : {raw['reference_id'].isna().sum()}")
    print(f"reference_id en double     : {raw['reference_id'].dropna().duplicated().sum()}")

    d_ref = raw["reference_id"].notna() & raw.duplicated(subset=["reference_id"], keep="first")
    print(f"dedup par reference_id     : {len(raw) - int(d_ref.sum())} lignes gardées")

    d_titre_brut = raw.duplicated(subset=["cle", "titre", "jour"], keep="first")
    print(f"dedup cle+titre+jour (trim): {len(raw) - int(d_titre_brut.sum())} lignes gardées "
          f"({int(d_titre_brut.sum())} doublons)")

    raw["titre_brut"] = raw["titre"].astype(str).str.strip()
    d_sans_trim = raw.duplicated(
        subset=["cle", raw["titre_brut"].name, "jour"], keep="first"
    ) if False else raw.assign(_t=raw["titre"]).duplicated(
        subset=["cle", "_t", "jour"], keep="first"
    )
    print(f"dedup sans trim du titre   : {len(raw) - int(d_sans_trim.sum())} lignes gardées "
          f"({int(d_sans_trim.sum())} doublons)")

    d_org_jour = raw.duplicated(subset=["cle", "jour"], keep="first")
    print(f"dedup cle+jour (max 1/j)   : {len(raw) - int(d_org_jour.sum())} lignes gardées "
          f"({int(d_org_jour.sum())} doublons)")

    # Titres nuls ?
    print(f"titre nul / vide           : {raw['titre'].isna().sum()} / "
          f"{(raw['titre'].fillna('').str.len() == 0).sum()}")

    # Structure des gaps selon la regle retenue (reference_id d'abord).
    df = raw[~d_ref].sort_values(["cle", "jour"]).copy()
    df["prec"] = df.groupby("cle")["jour"].shift(1)
    df["gap"] = (df["jour"] - df["prec"]).dt.days
    gaps = df[df["gap"].notna() & (df["gap"] > 0)]
    print(f"\navec dedup reference_id    : {len(df)} lignes, {len(gaps)} gaps > 0 j, "
          f"{int((gaps['gap'] >= 180).sum())} gaps >= 180 j")


if __name__ == "__main__":
    main()
