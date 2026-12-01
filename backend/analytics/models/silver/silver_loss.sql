with losses as (
    select * from {{ ref('stg_losses') }}
),

parties as (
    select tenant_id, name_key, party_id
    from {{ ref('silver_party_alias') }}
)

select
    md5(l.tenant_id || '|' || l.id::varchar) as loss_id,
    l.tenant_id,
    p.party_id,
    l.party_name                              as organisation,
    l.loss_date,
    l.reason
from losses l
left join parties p
    on l.tenant_id = p.tenant_id
   and {{ name_key('l.party_name') }} = p.name_key
