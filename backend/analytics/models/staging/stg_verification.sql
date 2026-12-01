{% set lake = var('lake', '../data/lake') %}

select
    coalesce(tenant_id, 'malibaara')        as tenant_id,
    id,
    organisation                            as party_name,
    try_cast(checked_on as date)             as checked_on,
    source,
    result,
    evidence_url,
    confidence,
    review,
    matched_name
from read_parquet('{{ lake }}/operational/organisation_verification.parquet')
