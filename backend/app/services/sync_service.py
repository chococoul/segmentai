"""Synchronisation des pages sources vers les tables opérationnelles.

Aucun ``DELETE`` : chaque lot s'écrit par clé naturelle (``content_key``
pour les offres, ``url`` pour les appels d'offres) et les lignes qui
quittent la page source passent à ``is_active = false`` — jamais
supprimées. Une synchro tronquée ou un parseur en panne ne peut donc
plus effacer l'historique : c'est le point de bascule de la phase 2.

Les lecteurs filtrent sur ``is_active`` : la vue « page du jour » reste
juste, l'historique reste consultable.

Deux subtilités de clé, vérifiées en base avant d'écrire ce module :

* la formule Python ci-dessous reproduit exactement celle posée par les
  migrations 3 et 4 (42/42 et 41/41 lignes identiques) ;
* les backfills de titre tournent *après* l'insertion et rendraient
  ``content_key`` périmé — d'où le recalcul final dans ``run_sync``.
"""

from __future__ import annotations

import hashlib
import logging
import re

import pandas as pd
from sqlalchemy import text

from app.database import engine
from app.services import job_titles, tender_titles
from app.services.dates_fr import parse_date_fr
from app.services.organisation_identity import canonical_name

logger = logging.getLogger(__name__)

TENANT_ID = "malibaara"

# Tables que ce module a le droit de désactiver, et leur colonne de clé.
# Table et colonne ne viennent jamais d'une donnée : uniquement de ce
# dictionnaire, donc pas d'interpolation SQL non maîtrisée.
_DEACTIVATABLE = {
    "publications": "content_key",
    "tenders": "url",
}


# ---------------------------------------------------------------------------
# Clés naturelles
# ---------------------------------------------------------------------------


def _norm(value) -> str:
    """Reproduit ``lower(trim(x))`` de PostgreSQL."""

    return (value or "").strip().lower()


def publication_key(nom, date_pub, titre) -> str:
    """Clé des offres d'emploi — identique à la migration 3."""

    date_part = date_pub.isoformat() if date_pub else ""
    raw = f"{_norm(nom)}|{date_part}|{_norm(titre)}"
    return hashlib.md5(raw.encode("utf-8")).hexdigest()


def tender_key(url, org, pub_date, title) -> str:
    """Clé des appels d'offres — identique à la migration 4.

    ``url`` et ``publication_date`` restent bruts (non normalisés) : c'est
    ce que fait la migration, et une divergence créerait des doublons.
    """

    raw = f"{url or ''}|{_norm(org)}|{pub_date or ''}|{_norm(title)}"
    return hashlib.md5(raw.encode("utf-8")).hexdigest()


def _clean(value):
    """NaN / NaT de pandas → ``None`` : PostgreSQL refuse NaN."""

    try:
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        pass
    return value


# ---------------------------------------------------------------------------
# Énoncés SQL
# ---------------------------------------------------------------------------

# L'index unique est partiel (``WHERE content_key IS NOT NULL``) : la
# clause ON CONFLICT doit le rappeler, sinon PostgreSQL ne sait pas
# l'inférer.
_UPSERT_PUBLICATION = text(
    """
    INSERT INTO publications (
        nom_entreprise, date_publication, type_publication, montant_fcfa,
        secteur, ville, titre, date_publication_date,
        tenant_id, content_key, first_seen_at, last_seen_at, is_active
    ) VALUES (
        :nom_entreprise, :date_publication, :type_publication, :montant_fcfa,
        :secteur, :ville, :titre, :date_publication_date,
        :tenant_id, :content_key, now(), now(), true
    )
    ON CONFLICT (content_key) WHERE content_key IS NOT NULL
    DO UPDATE SET
        date_publication      = EXCLUDED.date_publication,
        type_publication      = EXCLUDED.type_publication,
        montant_fcfa          = EXCLUDED.montant_fcfa,
        secteur               = EXCLUDED.secteur,
        ville                 = EXCLUDED.ville,
        -- Un titre lu vide n'efface jamais un titre déjà récupéré.
        titre                 = CASE
                                    WHEN coalesce(EXCLUDED.titre, '') = ''
                                    THEN publications.titre
                                    ELSE EXCLUDED.titre
                                END,
        date_publication_date = EXCLUDED.date_publication_date,
        last_seen_at          = now(),
        is_active             = true
    """
)

# Les appels d'offres se rapprochent par ``url`` : c'est la seule
# colonne unique et stable, et `tenders_details.json` ne porte pas le
# titre — on ne touche donc jamais à ``title`` ici.
_UPSERT_TENDER = text(
    """
    INSERT INTO tenders (
        url, title, organization, category, city,
        publication_date, deadline,
        tenant_id, content_key, first_seen_at, last_seen_at, is_active
    ) VALUES (
        :url, :title, :organization, :category, :city,
        :publication_date, :deadline,
        :tenant_id, :content_key, now(), now(), true
    )
    ON CONFLICT (url)
    DO UPDATE SET
        organization     = EXCLUDED.organization,
        category         = EXCLUDED.category,
        city             = EXCLUDED.city,
        publication_date = EXCLUDED.publication_date,
        deadline         = EXCLUDED.deadline,
        last_seen_at     = now(),
        is_active        = true
    """
)

# Recalcul de `content_key` en deux temps. Un seul énoncé ne passerait
# pas : si deux lignes échangent leur clé, la première modification
# heurte l'index unique avant la seconde.
#
# Étape 1 — neutraliser les clés appelées à changer. L'index est partiel
# et ignore les NULL : aucune collision pendant la bascule.
_REKEY_NEUTRALIZE_PUBLICATION = text(
    """
    WITH computed AS (
        SELECT id,
               md5(
                   coalesce(lower(trim(nom_entreprise)), '') || '|' ||
                   coalesce(date_publication_date::text, '') || '|' ||
                   coalesce(lower(trim(titre)), '')
               ) AS new_key,
               content_key AS old_key
        FROM publications
        WHERE tenant_id = :tenant
    )
    UPDATE publications p
    SET content_key = NULL
    FROM computed c
    WHERE p.id = c.id
      AND c.new_key IS DISTINCT FROM c.old_key
    """
)

# Étape 2 — réattribuer. Une seule ligne par clé cible (la plus ancienne
# gagne) et on n'écrit pas par-dessus une clé déjà portée par un autre
# enregistrement : un doublon réel reste sans clé plutôt que de faire
# échouer toute la synchronisation.
_REKEY_APPLY_PUBLICATION = text(
    """
    WITH computed AS (
        SELECT id,
               md5(
                   coalesce(lower(trim(nom_entreprise)), '') || '|' ||
                   coalesce(date_publication_date::text, '') || '|' ||
                   coalesce(lower(trim(titre)), '')
               ) AS new_key,
               row_number() OVER (
                   PARTITION BY md5(
                       coalesce(lower(trim(nom_entreprise)), '') || '|' ||
                       coalesce(date_publication_date::text, '') || '|' ||
                       coalesce(lower(trim(titre)), '')
                   )
                   ORDER BY id
               ) AS dup_rank
        FROM publications
        WHERE tenant_id = :tenant
    )
    UPDATE publications p
    SET content_key = c.new_key
    FROM computed c
    WHERE p.id = c.id
      AND c.dup_rank = 1
      AND c.new_key IS DISTINCT FROM p.content_key
      AND NOT EXISTS (
          SELECT 1 FROM publications q
          WHERE q.id <> p.id
            AND q.content_key = c.new_key
      )
    """
)

_REKEY_NEUTRALIZE_TENDER = text(
    """
    WITH computed AS (
        SELECT id,
               md5(
                   coalesce(url, '') || '|' ||
                   coalesce(lower(trim(organization)), '') || '|' ||
                   coalesce(publication_date, '') || '|' ||
                   coalesce(lower(trim(title)), '')
               ) AS new_key,
               content_key AS old_key
        FROM tenders
        WHERE tenant_id = :tenant
    )
    UPDATE tenders t
    SET content_key = NULL
    FROM computed c
    WHERE t.id = c.id
      AND c.new_key IS DISTINCT FROM c.old_key
    """
)

_REKEY_APPLY_TENDER = text(
    """
    WITH computed AS (
        SELECT id,
               md5(
                   coalesce(url, '') || '|' ||
                   coalesce(lower(trim(organization)), '') || '|' ||
                   coalesce(publication_date, '') || '|' ||
                   coalesce(lower(trim(title)), '')
               ) AS new_key,
               row_number() OVER (
                   PARTITION BY md5(
                       coalesce(url, '') || '|' ||
                       coalesce(lower(trim(organization)), '') || '|' ||
                       coalesce(publication_date, '') || '|' ||
                       coalesce(lower(trim(title)), '')
                   )
                   ORDER BY id
               ) AS dup_rank
        FROM tenders
        WHERE tenant_id = :tenant
    )
    UPDATE tenders t
    SET content_key = c.new_key
    FROM computed c
    WHERE t.id = c.id
      AND c.dup_rank = 1
      AND c.new_key IS DISTINCT FROM t.content_key
      AND NOT EXISTS (
          SELECT 1 FROM tenders u
          WHERE u.id <> t.id
            AND u.content_key = c.new_key
      )
    """
)


# ---------------------------------------------------------------------------
# Écriture
# ---------------------------------------------------------------------------


def _deactivate(conn, table: str, keys: set[str]) -> int:
    """Marque hors-page les lignes absentes du lot. Jamais de DELETE.

    Un lot vide ne doit rien désactiver : c'est le cas d'une page source
    que le parseur n'a pas su lire, et désactiver tout reviendrait à
    vider la vue du jour.
    """

    if table not in _DEACTIVATABLE:
        raise ValueError(f"Table non désactivable : {table}")

    if not keys:
        return 0

    key_column = _DEACTIVATABLE[table]
    placeholders = ", ".join(f":key{i}" for i in range(len(keys)))
    params = {"tenant": TENANT_ID}
    params.update({f"key{i}": key for i, key in enumerate(sorted(keys))})

    result = conn.execute(
        text(
            f"UPDATE {table} "
            f"SET is_active = false "
            f"WHERE tenant_id = :tenant "
            f"AND is_active "
            f"AND {key_column} NOT IN ({placeholders})"
        ),
        params,
    )
    return int(result.rowcount or 0)


def _upsert_publications(conn, frame: pd.DataFrame) -> set[str]:
    """Écrit les offres par `content_key`. Retourne les clés vues."""

    seen: set[str] = set()
    by_key: dict[str, dict] = {}

    for record in frame.to_dict(orient="records"):
        titre = _clean(record.get("titre"))
        key = publication_key(
            record.get("nom_entreprise"),
            _clean(record.get("date_publication_date")),
            titre,
        )
        # Deux offres strictement identiques dans un même lot : la
        # dernière gagne. Sans ce dédoublonnage, ON CONFLICT DO UPDATE
        # refuse d'écrire deux fois la même clé dans un même énoncé.
        by_key[key] = {
            "nom_entreprise": _clean(record.get("nom_entreprise")),
            "date_publication": _clean(record.get("date_publication")),
            "type_publication": _clean(record.get("type_publication")),
            "montant_fcfa": _clean(record.get("montant_fcfa")),
            "secteur": _clean(record.get("secteur")),
            "ville": _clean(record.get("ville")),
            "titre": titre,
            "date_publication_date": _clean(record.get("date_publication_date")),
            "tenant_id": TENANT_ID,
            "content_key": key,
        }
        seen.add(key)

    if by_key:
        conn.execute(_UPSERT_PUBLICATION, list(by_key.values()))

    deactivated = _deactivate(conn, "publications", seen)
    if deactivated:
        logger.info("%s offre(s) hors page marquée(s) inactive(s).", deactivated)

    return seen


def _upsert_tenders(conn, frame: pd.DataFrame) -> set[str]:
    """Écrit les appels d'offres par `url`. Retourne les clés vues."""

    seen: set[str] = set()
    by_url: dict[str, dict] = {}

    for record in frame.to_dict(orient="records"):
        url = _clean(record.get("url"))
        if not url:
            # Sans url pas de clé : la ligne ne peut pas être rapprochée.
            continue

        organization = _clean(record.get("organization"))
        publication_date = _clean(record.get("publication_date"))
        # `tenders_details.json` ne porte pas le titre : la colonne reste
        # vide à l'insertion, `tender_titles.backfill` la remplit ensuite.
        by_url[url] = {
            "url": url,
            "title": None,
            "organization": organization,
            "category": _clean(record.get("category")),
            "city": _clean(record.get("city")),
            "publication_date": publication_date,
            "deadline": _clean(record.get("deadline")),
            "tenant_id": TENANT_ID,
            "content_key": tender_key(url, organization, publication_date, None),
        }
        seen.add(url)

    if by_url:
        conn.execute(_UPSERT_TENDER, list(by_url.values()))

    deactivated = _deactivate(conn, "tenders", seen)
    if deactivated:
        logger.info("%s appel(s) d'offres hors page marqué(s) inactive(s).", deactivated)

    return seen


def recompute_content_keys() -> dict[str, int]:
    """Remet `content_key` en phase avec le titre réellement stocké.

    Les backfills de titre tournent après l'insertion : sans ce
    recalcul, une offre dont le titre a été complété porterait une clé
    calculée sur un titre vide — elle ne serait plus reconnue à la
    synchronisation suivante et serait réécrite en doublon.

    Échoue proprement : un doublon réel garde sa clé à NULL plutôt que
    de faire tomber la synchronisation entière.
    """

    counts: dict[str, int] = {}
    with engine.begin() as conn:
        for table, neutralize, apply in (
            ("publications", _REKEY_NEUTRALIZE_PUBLICATION, _REKEY_APPLY_PUBLICATION),
            ("tenders", _REKEY_NEUTRALIZE_TENDER, _REKEY_APPLY_TENDER),
        ):
            conn.execute(neutralize, {"tenant": TENANT_ID})
            result = conn.execute(apply, {"tenant": TENANT_ID})
            counts[table] = int(result.rowcount or 0)
    return counts


# ---------------------------------------------------------------------------
# Sources
# ---------------------------------------------------------------------------


def run_sync_jobs():

    jobs = []

    # Import local : Playwright n'est utile qu'à la synchronisation, jamais au
    # service HTTP. Le garder ici allège l'image de déploiement.
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:

        browser = p.chromium.launch(
            headless=True
        )

        page = browser.new_page()

        page.goto(
            "https://malibaara.com/jobs/search",
            timeout=60000
        )

        page.wait_for_timeout(8000)

        text_content = page.locator(
            "body"
        ).inner_text()

        browser.close()

    # Le titre est la ligne immédiatement avant « Date de Publication ».
    # `[^\n]*` (et non `.*?` avec DOTALL) évite d'aspirer l'en-tête de page ou
    # les cartes précédentes dans le premier titre.
    pattern = re.compile(
        r"(?P<titre>[^\n]*)\n"
        r"Date de Publication:\s*(?P<date_pub>.*?)\n"
        r"Date Limite:\s*(?P<date_limite>.*?)\n"
        r"(?P<secteur>.*?)\n"
        r".*?\n"
        r"Par\s+(?P<entreprise>.*?)\n",
        re.DOTALL
    )

    for match in pattern.finditer(
        text_content
    ):

        jobs.append(
            {
                "nom_entreprise":
                    match.group("entreprise").strip(),

                # Le titre est lu sur la page : plus fiable que le rapprochement
                # a posteriori quand un employeur publie plusieurs offres le
                # même jour (AFRIK EMPLOI en a publié sept le 12/11/2026).
                "titre":
                    " ".join(match.group("titre").split()),

                "date_publication":
                    match.group("date_pub").strip(),

                "type_publication":
                    "offre_emploi",

                "montant_fcfa":
                    None,

                "secteur":
                    match.group("secteur").strip(),

                "ville":
                    None,
            }
        )

    df = pd.DataFrame(jobs)

    if not df.empty:
        df = df[
            ~df["nom_entreprise"]
            .str.contains(
                "Accueil|Offres D'emploi",
                na=False
            )
        ]

    # Pas de dédoublonnage sur (entreprise, date, secteur) : vérifié sur le
    # texte réel, les 32 blocs ont tous un intitulé différent. Sept offres
    # AFRIK EMPLOI le même jour dans le même secteur sont sept postes, pas des
    # doublons de mise en page.

    # Le site écrit parfois le même client de deux façons : on écrit le nom
    # canonique à l'import, sinon le doublon revient à chaque synchronisation.
    if not df.empty:
        df["nom_entreprise"] = df["nom_entreprise"].map(canonical_name)

        # La récence se calcule sur `date_publication_date`, pas sur le texte
        # français. Sans cette colonne, une offre publiée aujourd'hui compte dans
        # les volumes mais reste invisible pour la récence : c'est ce qui affichait
        # « 237 jours de silence » sur un compte qui publiait en novembre.
        df["date_publication_date"] = df["date_publication"].map(parse_date_fr)

        illisibles = int(df["date_publication_date"].isna().sum())
        if illisibles:
            logger.warning(
                "%s date(s) de publication illisible(s) : elles compteront dans "
                "les volumes mais pas dans la récence.",
                illisibles,
            )

    # Ne jamais écrire un lot vide : un parseur qui ne trouve plus rien ne
    # doit ni effacer les publications existantes ni toutes les désactiver.
    if df.empty:
        raise RuntimeError(
            "Synchronisation annulée : aucune offre d'emploi lue sur la page "
            "source. Les publications existantes sont conservées."
        )

    with engine.begin() as conn:
        _upsert_publications(conn, df)

    return len(df)


def run_sync_tenders():

    try:

        tenders = pd.read_json(
            "tenders_details.json"
        )

        if tenders.empty:
            raise RuntimeError("fichier tenders_details.json vide")

        tenders["organization"] = tenders["organization"].map(canonical_name)

        with engine.begin() as conn:
            _upsert_tenders(conn, tenders)

        return len(tenders)

    except Exception as e:

        logger.warning(
            "Erreur tenders : %s",
            e
        )

        return 0


def run_sync():

    jobs_count = run_sync_jobs()

    tenders_count = run_sync_tenders()

    # `tenders_details.json` ne porte pas le titre : sans ce rattrapage, chaque
    # synchronisation reperdrait les 40 intitulés récupérés depuis l'API.
    titles = tender_titles.backfill(apply=True)

    # Même logique pour les offres d'emploi : `Jobs/list` porte le titre, le
    # fichier de synchronisation non. Sans ce rattrapage, une synchro
    # reblanchirait les intitulés à chaque passage.
    job_titles_report = job_titles.backfill(apply=True)

    # Les deux backfills viennent de modifier un titre : `content_key` doit
    # être recalculé, sinon la prochaine synchro ne reconnaîtra plus la ligne.
    rekeyed = recompute_content_keys()

    total = jobs_count + tenders_count

    with engine.begin() as conn:

        conn.execute(
            text("""
                INSERT INTO sync_logs
                (
                    records,
                    status
                )
                VALUES
                (
                    :records,
                    :status
                )
            """),
            {
                "records": total,
                "status": "success"
            }
        )

    return {
        "status": "success",
        "jobs": jobs_count,
        "tenders": tenders_count,
        "titles_filled": titles["filled"],
        "job_titles_filled": job_titles_report["filled"],
        "content_keys_refreshed": rekeyed,
        "total": total
    }
