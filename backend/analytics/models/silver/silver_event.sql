{# Un événement = un fait daté, rattaché ou non à une partie. #}
with attached as (
    select
        e.*,
        a.party_id,
        a.organisation as party_display_name,
        {{ name_key('e.party_name') }} as name_key
    from {{ ref('stg_events') }} e
    left join {{ ref('silver_party_alias') }} a
        on e.tenant_id = a.tenant_id
       and {{ name_key('e.party_name') }} = a.name_key
),

deduplicated as (
    select
        *,
        row_number() over (
            partition by tenant_id, source, coalesce(source_ref, row_hash)
            order by ingested_at desc, row_hash
        ) as rank
    from attached
)

select
    md5(tenant_id || '|' || source || '|' || coalesce(source_ref, row_hash)) as event_id,
    tenant_id,
    party_id,
    party_display_name                        as organisation,
    source,
    source_ref,
    event_type,
    occurred_on,
    closing_on,
    title,
    category,
    location,
    is_active,
    source_url,
    unit_value,
    row_hash,
    ingested_at,
    annee,
    run_id,
    party_id is not null                      as is_attached
from deduplicated
where rank = 1
