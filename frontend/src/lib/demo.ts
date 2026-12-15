/**
 * Mode démonstration publique (`VITE_DEMO_MODE=1`).
 *
 * L'instance de démonstration sert des données synthétiques et son API refuse
 * toute écriture (`WRITE_API_KEY` vide). Les actions impossibles — créer,
 * modifier, renouveler, synchroniser, joindre n8n — sont donc retirées de
 * l'interface plutôt que proposées puis rejetées : un visiteur ne doit pas
 * confondre une fonction désactivée avec un bug.
 *
 * La valeur est figée au build par Vite ; on ne peut pas basculer le mode à
 * l'exécution, ce qui est voulu (pas de risque d'activer les écritures par
 * erreur côté navigateur).
 */
export const DEMO_MODE = import.meta.env.VITE_DEMO_MODE === "1";
