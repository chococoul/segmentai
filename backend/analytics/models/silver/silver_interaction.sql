with interactions as (
    select * from {{ ref('stg_interactions') }}
),

parties as (
    select tenant_id, name_key, party_id
    from {{ ref('silver_party_alias') }}
)

select
    md5(i.tenant_id || '|' || i.source || '|' || coalesce(i.source_id::varchar, '')) as interaction_id,
    i.tenant_id,
    p.party_id,
    i.party_name                                as organisation,
    i.source,
    i.source_id,
    try_cast(i.occurred_at as date)             as occurred_on,
    i.channel,
    i.interaction_type,
    i.outcome,
    i.notes,
    'sortant'                                   as direction
from interactions i
left join parties p
    on i.tenant_id = p.tenant_id
   and {{ name_key('i.party_name') }} = p.name_key
