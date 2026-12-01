with events as (
    select * from {{ ref('silver_event') }}
)

select
    md5(tenant_id || '|' || event_id) as document_id,
    tenant_id,
    event_id,
    party_id,
    case
        when source = 'tenders' then 'page_appel_offres'
        when source = 'jobs' then 'page_offre'
        else 'page_source'
    end                                  as document_type,
    title,
    source_url                            as url,
    row_hash                              as content_hash,
    occurred_on                           as published_on,
    ingested_at                           as collected_at
from events
where source_url is not null
