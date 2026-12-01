-- Chaque événement rattaché pointe vers une partie existante.
select e.event_id
from {{ ref('silver_event') }} e
left join {{ ref('silver_party') }} p
    on e.tenant_id = p.tenant_id and e.party_id = p.party_id
where e.party_id is not null and p.party_id is null
