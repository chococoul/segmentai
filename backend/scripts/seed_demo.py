"""Jeu de démonstration synthétique pour l'instance publique de SegmentAI.

L'application est livrée avec des données réelles (Malibaara/D3K) en local.
Une instance publique ne doit jamais les exposer : ce script construit à la
place un portefeuille **entièrement fictif** qui exerce tous les écrans
(segmentation, réactivation, contrats, veille) sans aucune donnée client.

Usage :
    python scripts/seed_demo.py --reset --yes

Garde-fous :
* refuse de s'exécuter si la base contient déjà des lignes, sauf `--reset` ;
* `--reset` vide uniquement les tables de travail (jamais le schéma) ;
* aucune donnée n'est inventée à partir du contenu réel.

Le jeu est **déterministe** (`--seed`, défaut 42) : deux exécutions produisent
les mêmes organisations et les mêmes volumes, ce qui rend les captures d'écran
et les tests reproductibles.
"""

from __future__ import annotations

import argparse
import random
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import text  # noqa: E402

from app.database import engine  # noqa: E402

SCHEMA_DIR = BACKEND_DIR / "schema"
TENANT = "demo"

MOIS_FR = (
    "Janvier", "Février", "Mars", "Avril", "Mai", "Juin",
    "Juillet", "Août", "Septembre", "Octobre", "Novembre", "Décembre",
)

SECTEURS = [
    "Banque & Assurance",
    "Télécoms",
    "Mines & Énergie",
    "Distribution & Retail",
    "Construction & BTP",
    "Conseil & Services",
    "Santé",
    "Éducation & Formation",
    "Logistique & Transport",
    "Agro-industrie",
    "ONG & Développement",
    "Technologies",
]

VILLES = [
    "Bamako", "Sikasso", "Ségou", "Mopti", "Kayes",
    "Gao", "Tombouctou", "Koutiala", "Kati", "San",
]

# Noms volontairement fictifs : aucune société réelle n'est représentée.
ORGANISATIONS = [
    ("Sahel Distribution SA", "Distribution & Retail", "Bamako"),
    ("Niger Textile Group", "Distribution & Retail", "Ségou"),
    ("Bamako Retail Company", "Distribution & Retail", "Bamako"),
    ("Kénédougou Agro", "Agro-industrie", "Sikasso"),
    ("Mandé Construction", "Construction & BTP", "Bamako"),
    ("Djoliba Logistique", "Logistique & Transport", "Bamako"),
    ("Sikasso Ciment", "Construction & BTP", "Sikasso"),
    ("Mopti Santé Plus", "Santé", "Mopti"),
    ("Gao Mining Services", "Mines & Énergie", "Gao"),
    ("Tombouctou Tourisme", "Conseil & Services", "Tombouctou"),
    ("Banque du Fleuve", "Banque & Assurance", "Bamako"),
    ("Assurances Sahel Vie", "Banque & Assurance", "Bamako"),
    ("Télécom Mandé", "Télécoms", "Bamako"),
    ("Orange Digital Center", "Technologies", "Bamako"),
    ("Institut Supérieur de Kati", "Éducation & Formation", "Kati"),
    ("Clinique Pasteur de Ségou", "Santé", "Ségou"),
    ("Transport Sahel Express", "Logistique & Transport", "Bamako"),
    ("Agro Sahel Céréales", "Agro-industrie", "Ségou"),
    ("Mine d'Or de Kéniéba", "Mines & Énergie", "Kayes"),
    ("Énergie Solaire du Nord", "Mines & Énergie", "Gao"),
    ("ONG Sahel Solidarité", "ONG & Développement", "Bamako"),
    ("Fondation Djoliba", "ONG & Développement", "Mopti"),
    ("BTP Koutiala", "Construction & BTP", "Koutiala"),
    ("Assurance Niger", "Banque & Assurance", "Ségou"),
    ("Hôtel de la Corniche", "Conseil & Services", "Bamako"),
    ("Groupe Scolaire Espoir", "Éducation & Formation", "Bamako"),
    ("Pharmacie Centrale du Sahel", "Santé", "Bamako"),
    ("Sahel Tech Labs", "Technologies", "Bamako"),
    ("Faso Digital", "Technologies", "Bamako"),
    ("Riz du Delta", "Agro-industrie", "Mopti"),
    ("Coton du Sud", "Agro-industrie", "Sikasso"),
    ("Transports Kati", "Logistique & Transport", "Kati"),
    ("Imprimerie Nationale du Sahel", "Conseil & Services", "Bamako"),
    ("Bureau d'Études Mandé", "Conseil & Services", "Bamako"),
    ("Cabinet Juridique du Fleuve", "Conseil & Services", "Bamako"),
    ("Radio Kenedougou", "Technologies", "Sikasso"),
    ("Marché de Gros de Bamako", "Distribution & Retail", "Bamako"),
    ("Brasserie du Niger", "Agro-industrie", "Bamako"),
    ("Cimenterie de Gao", "Construction & BTP", "Gao"),
    ("Aéroport Services Mali", "Logistique & Transport", "Bamako"),
    ("Eau du Sahel", "Mines & Énergie", "Ségou"),
    ("École Numérique de Bamako", "Éducation & Formation", "Bamako"),
    ("Mutuelle Santé du Nord", "Santé", "Gao"),
    ("Coopérative Agricole de San", "Agro-industrie", "San"),
    ("Bamako Business School", "Éducation & Formation", "Bamako"),
    ("Sahel Assurances Conseil", "Banque & Assurance", "Bamako"),
    ("Niger Logistics", "Logistique & Transport", "Bamako"),
    ("Société de Bâtiment du Sud", "Construction & BTP", "Sikasso"),
    ("Centre de Formation de Mopti", "Éducation & Formation", "Mopti"),
    ("Clinique Espoir de Kayes", "Santé", "Kayes"),
    ("Mali Digital Services", "Technologies", "Bamako"),
    ("Teranga Voyages", "Conseil & Services", "Bamako"),
    ("Groupement des Artisans de Ségou", "Distribution & Retail", "Ségou"),
    ("Sahel Média Group", "Technologies", "Bamako"),
    ("Union des Coopératives du Nord", "ONG & Développement", "Gao"),
    ("Laboratoire Baguineda", "Santé", "Kati"),
    ("Société Forestière du Sahel", "Agro-industrie", "Sikasso"),
    ("Hôtellerie du Delta", "Conseil & Services", "Mopti"),
    ("Compagnie de Transit de Bamako", "Logistique & Transport", "Bamako"),
    ("Énergie Renouvelable de Kayes", "Mines & Énergie", "Kayes"),
    ("Camions du Sahel", "Logistique & Transport", "Bamako"),
    ("Cabinet Comptable Faso", "Conseil & Services", "Bamako"),
    ("Institut de Recherche du Sahel", "Éducation & Formation", "Bamako"),
]

POSTES = [
    "Comptable", "Développeur web", "Chargé de clientèle", "Assistant administratif",
    "Technicien réseau", "Commercial terrain", "Chef de projet", "Chauffeur",
    "Agent de sécurité", "Responsable logistique", "Analyste financier",
    "Community manager", "Ingénieur BTP", "Médecin généraliste", "Infirmier",
    "Enseignant", "Magasinier", "Technicien de maintenance", "Auditeur interne",
    "Responsable RH", "Data analyst", "Superviseur production", "QHSE",
    "Juriste d'entreprise", "Opérateur de saisie", "Formateur",
]

OBJETS_AO = [
    "Fourniture de matériel informatique",
    "Travaux de réhabilitation de bâtiments",
    "Prestation de services de nettoyage",
    "Acquisition de véhicules utilitaires",
    "Audit des états financiers",
    "Construction d'un centre de formation",
    "Fourniture de médicaments essentiels",
    "Installation de panneaux solaires",
    "Prestation de transport de marchandises",
    "Élaboration d'un plan stratégique",
    "Fourniture de denrées alimentaires",
    "Maintenance des équipements techniques",
    "Campagne de communication digitale",
    "Recrutement d'un cabinet de formation",
]

CATEGORIES_AO = [
    "Fournitures", "Travaux", "Services", "Prestations intellectuelles",
    "Informatique", "Construction", "Santé", "Énergie",
]

PROFILS = [
    # (profil, poids, min_pub, max_pub, anciennete_min_j, anciennete_max_j)
    ("vip", 8, 26, 60, 0, 20),
    ("regulier", 18, 9, 24, 0, 45),
    ("occasionnel", 12, 3, 8, 30, 120),
    ("risque", 10, 5, 20, 95, 200),
    ("perdu", 6, 3, 14, 400, 900),
    ("nouveau", 5, 1, 2, 0, 40),
]

# Clé = indice du profil dans PROFILS, valeur = nombre d'organisations visées.
OBJECTIF_PROFILS = {0: 8, 1: 18, 2: 12, 3: 10, 4: 6, 5: 5}


def _date_fr(value: date) -> str:
    return f"{value.day} {MOIS_FR[value.month - 1]} {value.year}"


def _apply_sql_files() -> None:
    """Applique le schéma de base puis les vues (idempotent)."""
    raw = engine.raw_connection()
    try:
        cursor = raw.cursor()
        for name in ("01_base.sql", "02_views.sql"):
            path = SCHEMA_DIR / name
            cursor.execute(path.read_text(encoding="utf-8"))
        raw.commit()
    finally:
        raw.close()


TABLES = (
    "client_notes",
    "client_campaigns",
    "client_reactivation_history",
    "client_loss_history",
    "organisation_verification",
    "contrats",
    "publications",
    "publications_archive",
    "tenders",
    "tenders_archive",
)


def _existing_rows() -> int:
    total = 0
    with engine.connect() as conn:
        for table in ("publications", "publications_archive", "tenders", "tenders_archive", "contrats"):
            total += int(conn.execute(text(f"SELECT count(*) FROM {table}")).scalar() or 0)
    return total


def _reset_tables() -> None:
    with engine.begin() as conn:
        conn.execute(text(f"TRUNCATE {', '.join(TABLES)} RESTART IDENTITY CASCADE"))


def _build_events(rng: random.Random, reference: date):
    """Construit les lignes de publications/appels et les contrats associés."""
    orgs = list(ORGANISATIONS)
    rng.shuffle(orgs)

    profils = []
    for index, cible in OBJECTIF_PROFILS.items():
        profils.extend([index] * cible)
    while len(profils) < len(orgs):
        profils.append(rng.choice([1, 2, 3]))
    rng.shuffle(profils)

    publications: list[dict] = []
    archives: list[dict] = []
    tenders: list[dict] = []
    tenders_archives: list[dict] = []
    contrats: list[dict] = []
    notes: list[dict] = []
    reactivations: list[dict] = []

    for (nom, secteur, ville), profil_index in zip(orgs, profils):
        _, _poids, min_pub, max_pub, anciennete_min, anciennete_max = PROFILS[profil_index]
        nombre = rng.randint(min_pub, max_pub)

        # Première activité il y a 1 à 3 ans, dernière activité selon le profil.
        derniere = reference - timedelta(days=rng.randint(anciennete_min, anciennete_max))
        premiere = derniere - timedelta(days=rng.randint(120, 900))

        for _ in range(nombre):
            jour = premiere + timedelta(days=rng.randint(0, max(1, (derniere - premiere).days)))
            poste = rng.choice(POSTES)
            ligne = {
                "titre": f"{poste} (H/F)",
                "date_publication": _date_fr(jour),
                "date_publication_date": jour,
                "nom_entreprise": nom,
                "secteur": secteur,
                "ville": ville,
                "montant_fcfa": rng.choice([0, 0, 0, 45000, 64900, 85000]),
            }
            # Les 45 derniers jours restent dans la table "active" ; le reste
            # part dans l'archive. Les deux tables ne se recouvrent pas.
            if (reference - jour).days <= 45 and profil_index != 4:
                publications.append(ligne)
            else:
                archives.append(ligne)

        # Appels d'offres : une partie seulement des organisations en publient.
        if profil_index in (0, 1, 2, 3) and rng.random() < 0.55:
            nb_ao = rng.randint(2, 14)
            for _ in range(nb_ao):
                jour = premiere + timedelta(days=rng.randint(0, max(1, (derniere - premiere).days)))
                objet = rng.choice(OBJETS_AO)
                echeance = jour + timedelta(days=rng.randint(15, 60))
                ligne_ao = {
                    "titre": f"{objet} — {ville}",
                    "date_publication": _date_fr(jour),
                    "date_publication_date": jour,
                    "organisation": nom,
                    "category": rng.choice(CATEGORIES_AO),
                    "city": ville,
                    "deadline": _date_fr(echeance),
                    "reference": f"AO-{reference.year}-{rng.randint(1000, 9999)}",
                }
                if echeance >= reference:
                    tenders.append(ligne_ao)
                else:
                    tenders_archives.append(ligne_ao)

        # Contrats : uniquement les comptes qui ont un volume crédible.
        if profil_index in (0, 1) and rng.random() < 0.6:
            duree = rng.choice([12, 12, 24, 36])
            echeance = reference + timedelta(days=rng.choice([-40, -12, 8, 25, 40, 65, 85, 120, 180, 260]))
            debut = echeance - timedelta(days=365 * (duree / 12))
            contrats.append(
                {
                    "nom_contrat": f"Contrat {secteur.split(' ')[0].lower()}-{rng.randint(100, 999)}",
                    "organisation": nom,
                    "type": rng.choice(["abonnement", "abonnement", "publication"]),
                    "objet": rng.choice(["recrutement", "sponsoring", "visibilite"]),
                    "date_debut": debut,
                    "date_fin": echeance,
                    "jobs_3ans": rng.randint(20, 90),
                    "tenders_3ans": rng.randint(0, 30),
                    "jobs_12m": rng.randint(8, 40),
                    "tenders_12m": rng.randint(0, 15),
                    "taux_consommation": rng.choice([28, 35, 42, 55, 68, 74, 85, 96]),
                    "valeur_estimee": rng.randint(4, 24) * 1_000_000,
                    "statut": rng.choice(["actif", "actif", "actif", "renouvele"]),
                    "note": "Contrat de démonstration (données synthétiques).",
                }
            )

        if profil_index in (0, 1, 3):
            notes.append(
                {
                    "organisation": nom,
                    "auteur": rng.choice(["A. Traoré", "M. Diallo", "S. Keita"]),
                    "note": rng.choice(
                        [
                            "Compte stratégique : suivi mensuel avec la direction.",
                            "Relance effectuée, en attente de retour du client.",
                            "Budget de recrutement annoncé pour le prochain trimestre.",
                        ]
                    ),
                }
            )
            reactivations.append(
                {
                    "organisation": nom,
                    "channel": rng.choice(["email", "téléphone", "visite"]),
                    "result": rng.choice(["positif", "sans réponse", "à relancer"]),
                    "notes": "Action de démonstration.",
                }
            )

    return publications, archives, tenders, tenders_archives, contrats, notes, reactivations


def _insert(conn, table: str, rows: list[dict]) -> None:
    if not rows:
        return
    columns = list(rows[0].keys())
    placeholders = ", ".join(f":{c}" for c in columns)
    conn.execute(
        text(f"INSERT INTO {table} ({', '.join(columns)}) VALUES ({placeholders})"),
        rows,
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reset", action="store_true", help="vide les tables avant de semer")
    parser.add_argument("--yes", action="store_true", help="ne demande pas de confirmation")
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    print("Schéma : application de 01_base.sql et 02_views.sql…")
    _apply_sql_files()

    existing = _existing_rows()
    if existing and not args.reset:
        print(
            f"La base contient déjà {existing} lignes. "
            "Relancez avec --reset pour la remplacer par le jeu de démonstration."
        )
        return 1

    if existing and args.reset and not args.yes:
        print(
            f"{existing} lignes existent déjà. Cette opération les SUPPRIME.\n"
            "Confirmez avec --yes."
        )
        return 1

    if existing:
        print(f"Réinitialisation de {existing} lignes…")
        _reset_tables()

    rng = random.Random(args.seed)
    reference = date.today()
    publications, archives, tenders, tenders_archives, contrats, notes, reactivations = _build_events(
        rng, reference
    )

    with engine.begin() as conn:
        _insert(
            conn,
            "publications",
            [
                {
                    "nom_entreprise": r["nom_entreprise"],
                    "date_publication": r["date_publication"],
                    "type_publication": "offre_emploi",
                    "montant_fcfa": r["montant_fcfa"],
                    "secteur": r["secteur"],
                    "ville": r["ville"],
                    "titre": r["titre"],
                    "date_publication_date": r["date_publication_date"],
                    "tenant_id": TENANT,
                }
                for r in publications
            ],
        )

        _insert(
            conn,
            "publications_archive",
            [
                {
                    "nom_entreprise": r["nom_entreprise"],
                    "date_publication": r["date_publication"],
                    "titre": r["titre"],
                    "secteur": r["secteur"],
                    "date_publication_date": r["date_publication_date"],
                    "source_url": None,
                    "source_page": None,
                }
                for r in archives
            ],
        )

        _insert(
            conn,
            "tenders",
            [
                {
                    "url": f"https://demo.segmentai.local/ao/{rng.randint(100000, 999999)}",
                    "title": r["titre"],
                    "organization": r["organisation"],
                    "category": r["category"],
                    "city": r["city"],
                    "publication_date": r["date_publication"],
                    "deadline": r["deadline"],
                    "created_at": datetime.combine(r["date_publication_date"], datetime.min.time()),
                    "tenant_id": TENANT,
                }
                for r in tenders
            ],
        )

        _insert(
            conn,
            "tenders_archive",
            [
                {
                    "titre": r["titre"],
                    "organisation": r["organisation"],
                    "date_publication": r["date_publication"],
                    "date_publication_date": r["date_publication_date"],
                }
                for r in tenders_archives
            ],
        )

        _insert(
            conn,
            "contrats",
            [
                {
                    "nom_contrat": c["nom_contrat"],
                    "organisation": c["organisation"],
                    "type": c["type"],
                    "objet": c["objet"],
                    "date_debut": c["date_debut"],
                    "date_fin": c["date_fin"],
                    "jobs_3ans": c["jobs_3ans"],
                    "tenders_3ans": c["tenders_3ans"],
                    "jobs_12m": c["jobs_12m"],
                    "tenders_12m": c["tenders_12m"],
                    "taux_consommation": c["taux_consommation"],
                    "valeur_estimee": c["valeur_estimee"],
                    "source_valeur": "estimee",
                    "statut": c["statut"],
                    "note": c["note"],
                    "tenant_id": TENANT,
                    "confidentiel": False,
                }
                for c in contrats
            ],
        )

        _insert(conn, "client_notes", [dict(n, tenant_id=TENANT) for n in notes])
        _insert(
            conn,
            "client_reactivation_history",
            [dict(r, tenant_id=TENANT) for r in reactivations],
        )

        # Référentiel de tenants : l'instance de démonstration se déclare.
        conn.execute(
            text(
                """
                INSERT INTO tenant (tenant_id, label, vertical, config_file, actif)
                VALUES (:id, :label, :vertical, :config, true)
                ON CONFLICT (tenant_id) DO UPDATE
                SET label = EXCLUDED.label, actif = true
                """
            ),
            {
                "id": TENANT,
                "label": "Démonstration publique",
                "vertical": "malibaara",
                "config": "verticals/malibaara.yaml",
            },
        )

    total_events = len(publications) + len(archives) + len(tenders) + len(tenders_archives)
    print("\nJeu de démonstration prêt :")
    print(f"  organisations          {len(ORGANISATIONS)}")
    print(f"  offres actives         {len(publications)}")
    print(f"  offres archivées       {len(archives)}")
    print(f"  appels ouverts         {len(tenders)}")
    print(f"  appels archivés        {len(tenders_archives)}")
    print(f"  événements au total    {total_events}")
    print(f"  contrats               {len(contrats)}")
    print(f"  notes / relances       {len(notes)} / {len(reactivations)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
