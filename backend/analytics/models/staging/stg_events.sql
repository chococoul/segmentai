{% set lake = var('lake', '../data/lake') %}

with raw_events as (
    select *
    from read_parquet(
        '{{ lake }}/bronze/tenant_id=*/source=*/annee=*/run_id=*/*.parquet',
        hive_partitioning = true,
        union_by_name = true
    )
)

select
    tenant_id,
    source,
    source_ref,
    event_type,
    party_name,
    party_source_id,
    try_cast(occurred_on as date)          as occurred_on,
    try_cast(closing_on as date)            as closing_on,
    title,
    category,
    location,
    is_active,
    source_url,
    try_cast(unit_value as decimal(14, 2))  as unit_value,
    row_hash,
    try_cast(ingested_at as timestamp)      as ingested_at,
    try_cast(annee as integer)              as annee,
    run_id
from raw_events
