-- Vues applicatives SegmentAI.
--
-- Elles sont la seule interface de lecture de `client_score.py` : le scoring
-- RFM, le churn et la réactivation ne connaissent que ces vues. Elles sont
-- donc recréées ici pour qu'une base neuve (démo, CI, poste de travail) se
-- comporte exactement comme la base historique.
--
-- Idempotent : CREATE OR REPLACE VIEW.

BEGIN;

-- Fil d'activité unifié : offres d'emploi (courantes + archives) et appels
-- d'offres (courants + archives). Une ligne = une publication.
CREATE OR REPLACE VIEW client_activities AS
SELECT
    publications.nom_entreprise AS organisation,
    publications.date_publication_date AS date_activite,
    'job'::text AS type_interaction,
    'publication_active'::text AS source
FROM publications
UNION ALL
SELECT
    publications_archive.nom_entreprise AS organisation,
    publications_archive.date_publication_date AS date_activite,
    'job'::text AS type_interaction,
    'publication_archive'::text AS source
FROM publications_archive
UNION ALL
SELECT
    tenders.organization AS organisation,
    (tenders.created_at)::date AS date_activite,
    'tender'::text AS type_interaction,
    'tender_active'::text AS source
FROM tenders
UNION ALL
SELECT
    tenders_archive.organisation AS organisation,
    tenders_archive.date_publication_date AS date_activite,
    'tender'::text AS type_interaction,
    'tender_archive'::text AS source
FROM tenders_archive;

-- Agrégat par organisation, sur les archives uniquement (historique long).
CREATE OR REPLACE VIEW client_history AS
SELECT
    nom_entreprise,
    count(*) AS total_publications
FROM publications_archive
WHERE nom_entreprise IS NOT NULL
GROUP BY nom_entreprise;

-- Agrégat archive : offres et appels comptés séparément.
CREATE OR REPLACE VIEW client_interactions AS
WITH jobs AS (
    SELECT
        publications_archive.nom_entreprise AS organisation,
        count(*) AS total_jobs,
        min(publications_archive.date_publication_date) AS premiere_activite,
        max(publications_archive.date_publication_date) AS derniere_activite
    FROM publications_archive
    WHERE publications_archive.nom_entreprise IS NOT NULL
    GROUP BY publications_archive.nom_entreprise
),
tenders AS (
    SELECT
        tenders_archive.organisation,
        count(*) AS total_tenders,
        min(tenders_archive.date_publication_date) AS premiere_tender,
        max(tenders_archive.date_publication_date) AS derniere_tender
    FROM tenders_archive
    WHERE tenders_archive.organisation IS NOT NULL
    GROUP BY tenders_archive.organisation
)
SELECT
    COALESCE(jobs.organisation, tenders.organisation) AS organisation,
    COALESCE(jobs.total_jobs, 0::bigint) AS total_jobs,
    COALESCE(tenders.total_tenders, 0::bigint) AS total_tenders,
    (COALESCE(jobs.total_jobs, 0::bigint) + COALESCE(tenders.total_tenders, 0::bigint)) AS total_interactions,
    LEAST(
        COALESCE(jobs.premiere_activite, '9999-12-31'::date),
        COALESCE(tenders.premiere_tender, '9999-12-31'::date)
    ) AS premiere_activite,
    GREATEST(
        COALESCE(jobs.derniere_activite, '1900-01-01'::date),
        COALESCE(tenders.derniere_tender, '1900-01-01'::date)
    ) AS derniere_activite
FROM jobs
FULL JOIN tenders ON jobs.organisation = tenders.organisation;

-- Agrégat temps réel : inclut les publications encore actives.
CREATE OR REPLACE VIEW client_interactions_realtime AS
SELECT
    organisation,
    count(*) AS total_interactions,
    count(*) FILTER (WHERE type_interaction = 'job'::text) AS total_jobs,
    count(*) FILTER (WHERE type_interaction = 'tender'::text) AS total_tenders,
    min(date_activite) AS premiere_activite,
    max(date_activite) AS derniere_activite
FROM client_activities
WHERE organisation IS NOT NULL
GROUP BY organisation;

-- Priorisation historique (archive figée, conservée pour compatibilité).
CREATE OR REPLACE VIEW client_reactivation AS
SELECT
    organisation,
    total_jobs,
    total_tenders,
    total_interactions,
    premiere_activite,
    derniere_activite,
    (CURRENT_DATE - derniere_activite) AS jours_inactivite,
    CASE
        WHEN total_interactions >= 500 AND (CURRENT_DATE - derniere_activite) <= 90 THEN 'Critique'::text
        WHEN total_interactions >= 200 AND (CURRENT_DATE - derniere_activite) <= 180 THEN 'Haute'::text
        WHEN total_interactions >= 50 THEN 'Normale'::text
        ELSE 'Faible'::text
    END AS priorite,
    CASE
        WHEN total_interactions >= 500 AND (CURRENT_DATE - derniere_activite) <= 90 THEN 'Appel immédiat'::text
        WHEN total_interactions >= 200 AND (CURRENT_DATE - derniere_activite) <= 180 THEN 'Relance commerciale'::text
        WHEN total_interactions >= 50 THEN 'Campagne email'::text
        ELSE 'Surveillance'::text
    END AS action
FROM client_interactions;

CREATE OR REPLACE VIEW client_reactivation_priority AS
SELECT
    organisation,
    total_jobs,
    total_tenders,
    total_interactions,
    premiere_activite,
    derniere_activite,
    (CURRENT_DATE - derniere_activite) AS jours_inactivite,
    score_reactivation,
    CASE
        WHEN score_reactivation >= 80 THEN 'Critique'::text
        WHEN score_reactivation >= 60 THEN 'Haute'::text
        WHEN score_reactivation >= 40 THEN 'Normale'::text
        ELSE 'Faible'::text
    END AS priorite,
    CASE
        WHEN score_reactivation >= 80 THEN 'Appel immédiat'::text
        WHEN score_reactivation >= 60 THEN 'Relance commerciale'::text
        WHEN score_reactivation >= 40 THEN 'Campagne email'::text
        ELSE 'Surveillance'::text
    END AS action
FROM (
    SELECT
        client_interactions.organisation,
        client_interactions.total_jobs,
        client_interactions.total_tenders,
        client_interactions.total_interactions,
        client_interactions.premiere_activite,
        client_interactions.derniere_activite,
        round(
            LEAST(CURRENT_DATE - client_interactions.derniere_activite, 1000) / 10.0
            + LEAST(client_interactions.total_interactions, 500::bigint) / 10.0
            + LEAST(client_interactions.total_tenders, 100::bigint) / 2.0,
            0
        ) AS score_reactivation
    FROM client_interactions
    WHERE (CURRENT_DATE - client_interactions.derniere_activite) >= 90
) t;

CREATE OR REPLACE VIEW client_reactivation_realtime AS
SELECT
    organisation,
    total_jobs,
    total_tenders,
    total_interactions,
    premiere_activite,
    derniere_activite,
    (CURRENT_DATE - derniere_activite) AS jours_inactivite,
    round(
        LEAST(CURRENT_DATE - derniere_activite, 1000) / 10.0
        + LEAST(total_interactions, 500::bigint) / 10.0
        + LEAST(total_tenders, 100::bigint) / 2.0,
        0
    ) AS score_reactivation
FROM client_interactions_realtime;

-- Comptes présents dans l'archive mais absents des publications courantes.
CREATE OR REPLACE VIEW dormant_clients AS
SELECT
    nom_entreprise,
    count(*) AS total_publications,
    min(date_publication_date) AS premiere_publication,
    max(date_publication_date) AS derniere_publication
FROM publications_archive
WHERE nom_entreprise IS NOT NULL
  AND nom_entreprise NOT IN (SELECT DISTINCT publications.nom_entreprise FROM publications)
GROUP BY nom_entreprise;

CREATE OR REPLACE VIEW dormant_clients_priority AS
SELECT
    nom_entreprise,
    total_publications,
    derniere_publication,
    (CURRENT_DATE - derniere_publication) AS jours_absence,
    CASE
        WHEN total_publications >= 200 AND (CURRENT_DATE - derniere_publication) <= 90 THEN 'Critique'::text
        WHEN total_publications >= 100 AND (CURRENT_DATE - derniere_publication) <= 180 THEN 'Haute'::text
        WHEN total_publications >= 50 THEN 'Normale'::text
        ELSE 'Faible'::text
    END AS priorite,
    CASE
        WHEN (CURRENT_DATE - derniere_publication) <= 90 THEN total_publications * 10
        WHEN (CURRENT_DATE - derniere_publication) <= 180 THEN total_publications * 5
        WHEN (CURRENT_DATE - derniere_publication) <= 365 THEN total_publications * 3
        ELSE total_publications
    END AS score_reactivation
FROM dormant_clients;

-- Dates françaises du site source ("12 Novembre 2026") -> date SQL.
CREATE OR REPLACE FUNCTION fr_date_to_date(date_fr text)
RETURNS date
LANGUAGE sql
AS $function$
SELECT to_date(
    replace(
    replace(
    replace(
    replace(
    replace(
    replace(
    replace(
    replace(
    replace(
    replace(
    replace(
    replace($1,
        'Janvier', 'January'),
        'Février', 'February'),
        'Mars', 'March'),
        'Avril', 'April'),
        'Mai', 'May'),
        'Juin', 'June'),
        'Juillet', 'July'),
        'Août', 'August'),
        'Septembre', 'September'),
        'Octobre', 'October'),
        'Novembre', 'November'),
        'Décembre', 'December'),
    'DD Month YYYY'
);
$function$;

COMMIT;
