with events as (
    select * from {{ ref('silver_event') }}
    where occurred_on is not null
)

select
    tenant_id,
    date_trunc('month', occurred_on)::date as mois,
    source,
    count(*)                               as events,
    current_timestamp                      as updated_at
from events
group by tenant_id, mois, source
