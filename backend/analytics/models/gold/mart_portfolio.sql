with events as (
    select * from {{ ref('silver_event') }}
    where party_id is not null
),

distinct_days as (
    select distinct tenant_id, party_id, occurred_on
    from events
    where occurred_on is not null
),

gaps as (
    select
        tenant_id,
        party_id,
        date_diff(
            'day',
            lag(occurred_on) over (partition by tenant_id, party_id order by occurred_on),
            occurred_on
        ) as gap_days
    from distinct_days
),

rhythm as (
    select
        tenant_id,
        party_id,
        median(gap_days) as median_gap_days
    from gaps
    where gap_days > 0
    group by tenant_id, party_id
),

aggregated as (
    select
        tenant_id,
        party_id,
        count(*)                                                   as total_events,
        count(*) filter (where event_type = 'offre_publiee')       as jobs,
        count(*) filter (where event_type = 'ao_publiee')          as tenders,
        count(*) filter (where event_type = 'remboursement')       as refunds,
        count(*) filter (where event_type = 'panier_abandonne')    as abandons,
        count(*) filter (where event_type = 'absence')             as absences,
        sum(coalesce(unit_value, 0))                               as monetary,
        count(*) filter (where is_active)                          as active_events,
        count(*) filter (where occurred_on >= current_date - 90)   as events_90d,
        count(*) filter (where occurred_on >= current_date - 365)  as events_365d,
        min(occurred_on)                                           as first_event_on,
        max(occurred_on)                                           as last_event_on,
        max(organisation)                                          as organisation
    from events
    group by tenant_id, party_id
),

contracts as (
    select
        tenant_id,
        party_id,
        count(*)                                                  as nb_contrats,
        bool_or(statut in ('actif', 'renouvele'))                 as has_contract
    from {{ ref('silver_contract') }}
    where party_id is not null
    group by tenant_id, party_id
),

losses as (
    select tenant_id, party_id, max(loss_date) as last_loss_date
    from {{ ref('silver_loss') }}
    where party_id is not null
    group by tenant_id, party_id
)

select
    a.tenant_id,
    a.party_id,
    a.organisation,
    a.first_event_on,
    a.last_event_on,
    a.total_events,
    a.jobs,
    a.tenders,
    a.refunds,
    a.abandons,
    a.absences,
    a.monetary,
    a.active_events,
    a.events_90d,
    a.events_365d,
    date_diff('day', a.last_event_on, current_date)::integer as days_since_last_event,
    r.median_gap_days,
    coalesce(c.has_contract, false)                            as has_contract,
    coalesce(c.nb_contrats, 0)                                 as nb_contrats,
    l.last_loss_date,
    l.last_loss_date is not null                               as is_lost,
    current_timestamp                                          as updated_at
from aggregated a
left join rhythm r
    on a.tenant_id = r.tenant_id and a.party_id = r.party_id
left join contracts c
    on a.tenant_id = c.tenant_id and a.party_id = c.party_id
left join losses l
    on a.tenant_id = l.tenant_id and a.party_id = l.party_id
