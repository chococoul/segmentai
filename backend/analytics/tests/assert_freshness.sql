{{ config(severity='warn') }}

-- Fraîcheur : alerte (non bloquante) si le bronze n'a rien reçu depuis 7 jours.
select max(ingested_at) as last_ingestion
from {{ ref('silver_event') }}
having max(ingested_at) < current_timestamp - interval 7 day
