with contracts as (
    select * from {{ ref('mart_contracts') }}
),

usage as (
    select
        tenant_id,
        party_id,
        count(*) filter (where occurred_on >= current_date - 365) as events_12m
    from {{ ref('silver_event') }}
    where party_id is not null
    group by tenant_id, party_id
)

select
    c.tenant_id,
    c.contract_id,
    c.party_id,
    c.organisation,
    coalesce(u.events_12m, 0)                                  as events_12m,
    case
        when c.taux_consommation is not null and c.taux_consommation > 0
            then round(
                (coalesce(c.jobs_12m, 0) + coalesce(c.tenders_12m, 0))
                / (c.taux_consommation / 100.0)
            )::integer
        else null
    end                                                        as volume_contractuel,
    case
        when c.taux_consommation is not null and c.taux_consommation > 0
            then round(
                coalesce(u.events_12m, 0)
                / nullif(
                    (coalesce(c.jobs_12m, 0) + coalesce(c.tenders_12m, 0))
                    / (c.taux_consommation / 100.0),
                    0
                ),
                3
            )
        else null
    end                                                        as usage_ratio,
    case
        when c.taux_consommation is not null and c.taux_consommation > 0
            then (coalesce(u.events_12m, 0)
                  / nullif(
                      (coalesce(c.jobs_12m, 0) + coalesce(c.tenders_12m, 0))
                      / (c.taux_consommation / 100.0),
                      0
                  )) < 0.5
        else false
    end                                                        as alerte_sous_usage,
    current_timestamp                                          as updated_at
from contracts c
left join usage u
    on c.tenant_id = u.tenant_id and c.party_id = u.party_id
