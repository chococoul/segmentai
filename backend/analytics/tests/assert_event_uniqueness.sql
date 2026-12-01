-- Aucun doublon d'événement : la clé de dédoublonnage doit être unique.
select event_id, count(*) as occurrences
from {{ ref('silver_event') }}
group by event_id
having count(*) > 1
