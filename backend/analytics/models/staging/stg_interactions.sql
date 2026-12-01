{% set lake = var('lake', '../data/lake') %}

with notes as (
    select
        coalesce(tenant_id, 'malibaara')    as tenant_id,
        'note'                              as source,
        id                                  as source_id,
        organisation                        as party_name,
        try_cast(note_date as timestamp)    as occurred_at,
        'note interne'                      as channel,
        'note'                              as interaction_type,
        null                                as outcome,
        note                                as notes
    from read_parquet('{{ lake }}/operational/client_notes.parquet')
),

campaigns as (
    select
        coalesce(tenant_id, 'malibaara')    as tenant_id,
        'campagne'                          as source,
        id                                  as source_id,
        organisation                        as party_name,
        try_cast(send_date as timestamp)    as occurred_at,
        channel                             as channel,
        'campagne'                          as interaction_type,
        status                              as outcome,
        notes                               as notes
    from read_parquet('{{ lake }}/operational/client_campaigns.parquet')
),

reactivations as (
    select
        coalesce(tenant_id, 'malibaara')    as tenant_id,
        'relance'                           as source,
        id                                  as source_id,
        organisation                        as party_name,
        try_cast(action_date as timestamp)  as occurred_at,
        channel                             as channel,
        'relance'                           as interaction_type,
        result                              as outcome,
        notes                               as notes
    from read_parquet('{{ lake }}/operational/client_reactivation_history.parquet')
)

select * from notes
union all by name
select * from campaigns
union all by name
select * from reactivations
