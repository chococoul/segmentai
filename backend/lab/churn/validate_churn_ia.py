"""Validation expérimentale du modèle de churn supervisé.

Produit le rapport attendu pour défendre le modèle :
  1. Variables utilisées
  2. Qualité des labels
  3. Métriques de validation (2 protocoles + baselines + calibration)
  4. Limites du modèle
  5. Smoke test sur un compte réel

Usage, depuis `backend/` : .venv\\Scripts\\python.exe -m lab.churn.validate_churn_ia [organisation]
Écrit `churn_model_ia.pkl` à côté du module (artefact local, non versionné).
"""

import sys
from datetime import date

import pandas as pd

from . import churn_ai


def section(titre):
    print("\n" + "=" * 78)
    print(titre)
    print("=" * 78)


def table_calibration(table):
    print(f"  {'intervalle':<12} {'prob. prédite':>14} {'taux observé':>13} {'effectif':>9}")
    for c in table:
        print(f"  {c['intervalle']:<12} {c['prob_moyenne']:>14.3f} "
              f"{c['taux_observe']:>13.3f} {c['effectif']:>9}")


def ligne(nom, m):
    if not m:
        print(f"  {nom:<28} indisponible")
        return
    print(
        f"  {nom:<28} AUC {m.get('auc') or 0:.4f} | "
        f"PR-AUC {m.get('pr_auc') or 0:.4f} | "
        f"Acc {m['accuracy']:.4f} | Prec {m['precision']:.4f} | "
        f"Rec {m['recall']:.4f} | F1 {m['f1']:.4f} | "
        f"Brier {m['brier']:.4f}"
    )


# ============================================================================
def partie_variables():
    section("1. VARIABLES UTILISEES")

    print(f"{'feature':<26} {'libelle':<46} {'type'}")
    print("-" * 96)
    types = {
        "jours_silence": "entier (jours)",
        "publications_12m": "entier",
        "tendance_activite": "réel 0-3 (ratio 6m/6m)",
        "part_ao": "réel 0-1",
        "anciennete_jours": "entier (jours)",
        "nb_gaps_precedents": "entier",
        "gap_median_precedent": "réel (jours)",
        "valeur_12m": "entier (FCFA)",
        "jours_depuis_contact": "entier (jours, 9999 = aucun)",
        "touches_90j": "entier",
        "taux_reponse": "réel 0-1",
    }
    for f in churn_ai.FEATURES:
        print(f"{f:<26} {churn_ai.LIBELLES[f]:<46} {types[f]}")

    evenements = churn_ai.charger_evenements()

    print("\nsources des événements (mêmes que la vue client_activities) :")
    print(f"  lignes après dedup      : {len(evenements):>7}")
    print(f"  organisations           : {evenements['cle'].nunique():>7}")
    print(f"  jobs / AO               : "
          f"{int((evenements['est_ao'] == 0).sum())} / {int((evenements['est_ao'] == 1).sum())}")
    print(f"  périmètre               : "
          f"{evenements['jour'].min().date()} -> {evenements['jour'].max().date()}")

    return evenements


# ============================================================================
def partie_labels(evenements):
    section("2. QUALITE DES LABELS")

    print(f"cible : encore silencieux à H = {churn_ai.HORIZON_JOURS} jours "
          f"(label 1) / réactivation avant H (label 0)")
    print(f"pas de l'instantané : tous les {churn_ai.PAS_JOURS} jours de silence")

    df = evenements.sort_values(["cle", "jour"]).copy()
    df["precedente"] = df.groupby("cle")["jour"].shift(1)
    df["gap"] = (df["jour"] - df["precedente"]).dt.days

    # Chaque lacune inter-publications est close : elle se termine par une
    # publication observée. Issue toujours connue.
    gaps = df[df["gap"].notna() & (df["gap"] > 0)].copy()

    print(f"\n-- Lacunes inter-publications (issues observées) --")
    print(f"lacunes > 0 j            : {len(gaps)}")
    distribution = pd.cut(
        gaps["gap"],
        bins=[0, 7, 30, 89, 179, 364, 729, 10**7],
        labels=["1-7j", "8-30j", "31-89j", "90-179j", "180-364j", "365-729j", "730j+"],
    ).value_counts().sort_index()
    for tranche, n in distribution.items():
        print(f"  {str(tranche):<10} {int(n):>6}")
    print(f"fermeture >= 180 j        : {int((gaps['gap'] >= 180).sum())} "
          f"(source principale des positifs issus de lacunes closes)")

    # Silences en cours : aujourd'hui - dernière publication, par organisation.
    derniere = df.groupby("cle")["jour"].max()
    silences = (pd.Timestamp(date.today()) - derniere).dt.days
    tailles = df.groupby("cle").size()
    print(f"\n-- Silences en cours (censoring) --")
    print(f"organisations >= 2 pub    : {int((tailles >= 2).sum())}")
    print(f"organisations = 1 pub     : {int((tailles == 1).sum())} "
          f"(silence = ancienneté de la donnée)")
    en_cours = pd.cut(
        silences,
        bins=[-1, 30, 89, 179, 364, 10**7],
        labels=["<=30j", "31-89j", "90-179j", "180-364j", "365j+"],
    ).value_counts().sort_index()
    for tranche, n in en_cours.items():
        print(f"  {str(tranche):<10} {int(n):>6} organisations")

    jeu = churn_ai.build_training_set()

    print(f"\n-- Jeu d'entraînement --")
    print(f"instantanés générés       : {len(jeu)}")
    print(f"organisations couvertes   : {jeu['organisation'].nunique()}")
    print(f"dates d'instantanés       : {jeu['ref'].min().date()} -> {jeu['ref'].max().date()}")

    print("\nlabel churn :")
    for valeur, n in jeu["churn"].value_counts().sort_index().items():
        print(f"  {valeur} : {int(n):>7} {100 * n / len(jeu):>6.1f} %")

    print("\nprovenance des instantanés (traçabilité du label) :")
    for source, n in jeu["source"].value_counts().items():
        sous = jeu[jeu["source"] == source]
        pos = int(sous["churn"].sum())
        print(f"  {source:<20} {int(n):>6} instantanés, {pos:>6} positifs, "
          f"{len(sous) - pos:>6} négatifs")

    print("\nfeatures : complétude")
    print(f"  {'feature':<26} {'non nuls':>9} {'couverture':>11} {'médiane':>12}")
    for f in churn_ai.FEATURES:
        s = pd.to_numeric(jeu[f], errors="coerce")
        med = s.median() if s.notna().any() else float("nan")
        print(f"  {f:<26} {int(s.notna().sum()):>9} "
              f"{100 * s.notna().mean():>10.1f}% {med:>12.2f}")

    return jeu


# ============================================================================
def partie_metriques():
    section("3. METRIQUES DE VALIDATION")

    bundle, metriques = churn_ai.entrainer_et_valider(force=True)

    print("\n-- Protocole A : validation croisée groupée (5 splits, comptes disjoints) --")
    ligne("RandomForest (modèle)", metriques["group_cv"])
    if metriques["group_cv"]:
        print(f"  {'':<28} écart-type AUC {metriques['group_cv'].get('auc_ecart_type')}")
    ligne("Régression logistique (réf.)", metriques["logistique_group_cv"])

    temp = metriques["temporel"]
    print("\n-- Protocole B : split temporel (train < cutoff, test >= cutoff) --")
    if temp:
        print(f"  cutoff                   : {temp['cutoff']}")
        ligne("RandomForest", temp["metriques"])
        bl = temp["baselines"]
        print(f"  {'Baseline silence seul':<28} AUC {bl['auc_silence_seul']:.4f} | "
              f"PR-AUC {bl['pr_auc_silence_seul']:.4f}")
        print(f"  {'Baseline prévalence':<28} Brier {bl['brier_prevalence']:.4f} "
              f"(p = {bl['prevalence_entrainement']:.3f})")
        print("\n  calibration du modèle brut (diagnostic) :")
        table_calibration(temp["calibration"])
    else:
        print("  split temporel indisponible (classes manquantes)")

    print("\n-- Calibration retenue : isotonique sur OOF (GroupKFold 5, comptes disjoints) --")
    ob, oc = metriques["oof_brut"], metriques["oof_calibre"]
    print(f"  {'brut':<28} AUC {ob['auc']:.4f} | Brier {ob['brier']:.4f}")
    print(f"  {'calibré (isotonique)':<28} AUC {oc['auc']:.4f} | Brier {oc['brier']:.4f}")
    print("  table après calibration (probabilité annoncée vs taux observé) :")
    table_calibration(metriques["table_calibration"])

    print("\n-- Importance des variables (modèle final) --")
    for imp in metriques["importances"]:
        barre = "#" * int(round(imp["part"] * 60))
        print(f"  {imp['libelle']:<46} {imp['part']:.3f} {barre}")

    print(f"\njeu final : {metriques['echantillons']} instantanés, "
          f"{metriques['positifs']} positifs "
          f"({metriques['taux_positifs']:.1%}), "
          f"{metriques['organisations']} organisations")
    print(f"modèle sauvegardé : {churn_ai.MODEL_PATH}")

    return bundle, metriques


# ============================================================================
def partie_limites(metriques):
    section("4. LIMITES DU MODELE (a afficher telles quelles)")

    limites = [
        "1. Événement observé = publication sur la plateforme. Un client peut "
        "rester actif hors plateforme : le label mesure l'activité observée, "
        "pas l'activité réelle du compte (bruit de label incompressible).",

        "2. Couverture de collecte inégale dans le temps : l'archive jobs "
        "s'arrête au 29/09/2026 et les AO au 09/09/2026, la table tenders "
        "active ne conserve que la journée. Les silences récents des derniers "
        "mois peuvent être surestimés.",

        "3. Population hétérogène : 679 organisations dont 292 n'ont qu'une "
        "seule publication. Pour ces comptes, les features de tendance sont "
        "plates et la prédiction est peu discriminante — elle converge vers "
        "l'issue observée de ces comptes (attrition quasi certaine), ce qui "
        "est juste mais peu informatif pour piloter un portefeuille actif.",

        "4. Censoring : les silences en cours ne sont étiquetés que lorsque "
        "l'issue est déjà tranchée (silence observé > t + 180 j). Les issues "
        "inconnues sont écartées, pas devinées. Les positifs proviennent "
        "majoritairement de ces silences longs déjà observés.",

        "5. CRM quasi vide (3 actions sur toute la base) : les 3 features CRM "
        "ont une importance mesurée ≈ 0 dans le modèle actuel. Leur poids "
        "réel apparaîtra quand les commerciaux saisiront leurs actions.",

        "6. Horizon unique de 180 jours : une probabilité à 30, 90 ou 365 "
        "jours demanderait un modèle (ou un modèle multi-tâches) par horizon.",

        "7. Jeux presque équilibrés (≈ 45 % / 55 %) car chaque état de "
        "silence long génère plusieurs instantanés positifs. Le seuil de "
        "décision 0.5 n'est pas optimisé métier ; la calibration isotonique "
        "corrige le niveau moyen des probabilités, pas le classement par "
        "segment.",

        "8. Validation interne uniquement (mêmes sources, mêmes comptes "
        "scrapés). Aucune validation externe sur une période ou un marché "
        "différent : ne pas présenter les métriques comme un résultat "
        "prospectif hors périmètre.",

        "9. Calibration isotonique ajustée sur les mêmes prédictions OOF "
        "qu'elle corrige (pratique standard, type CalibratedClassifierCV) : "
        "le Brier après calibration est optimiste d'un très léger biais "
        "d'ajustement.",
    ]

    for texte in limites:
        print(f"\n  {texte}")


# ============================================================================
def partie_smoke_test(bundle, evenements):
    section("5. SMOKE TEST : PREDICTION SUR UN COMPTE REEL")

    if len(sys.argv) > 1:
        cible = sys.argv[1]
    else:
        volumes = evenements.groupby("cle").size().sort_values(ascending=False)
        cible = volumes.index[0]

    features = churn_ai.features_du_compte(cible)

    if features is None:
        print(f"compte introuvable : {cible}")
        return

    print(f"compte : {cible}\n")
    for f in churn_ai.FEATURES:
        print(f"  {churn_ai.LIBELLES[f]:<46} "
              f"{churn_ai._valeur_lisible(f, features[f])}")

    prediction = churn_ai.predire_churn(features, bundle)

    print(f"\nprobabilité de churn  : {prediction['probabilite']} % "
          f"(compte médian de référence : {prediction['probabilite_compte_median']} %)")
    print(f"confiance             : {prediction['confiance']} % "
          f"({prediction['niveau_confiance']})")
    print("\nfacteurs (valeurs de Shapley, points de pourcentage) :")
    for facteur in prediction["facteurs"][:6]:
        sens = "+" if facteur["contribution"] >= 0 else "-"
        print(f"  {facteur['libelle']:<46} {facteur['valeur']:>14} "
              f"  {sens}{abs(facteur['contribution']):.1f} pts")

    somme = sum(f["contribution"] for f in prediction["facteurs"])
    ecart_additivite = abs(
        somme - (prediction["probabilite"] - prediction["probabilite_compte_median"])
    )
    print(f"\ncontrôle d'additivité : somme des contributions {somme:+.1f} pts "
          f"vs écart annoncé {prediction['probabilite'] - prediction['probabilite_compte_median']:+d} pts "
          f"(|écart| = {ecart_additivite:.1f}, arrondis d'affichage)")


# ============================================================================
def main():
    evenements = partie_variables()
    partie_labels(evenements)
    bundle, metriques = partie_metriques()
    partie_limites(metriques)
    partie_smoke_test(bundle, evenements)


if __name__ == "__main__":
    main()
