{# Référentiel des parties : un nom canonique = un `party_id` stable.

   Un alias confirmé ne crée pas une deuxième partie : les deux graphies sont
   ramenées à la même clé canonique. `source_keys` conserve les graphies
   rencontrées pour que les faits puissent être rattachés sans ambiguïté. #}
with names as (
    select
        tenant_id,
        party_name,
        {{ name_key('party_name') }} as name_key,
        occurred_on,
        ingested_at
    from {{ ref('stg_events') }}
    where party_name is not null
),

resolved as (
    select
        n.*,
        coalesce(al.canonical_name, n.party_name) as canonical_name,
        {{ name_key('coalesce(al.canonical_name, n.party_name)') }} as canonical_key,
        al.canonical_name is not null as alias_applied
    from names n
    left join {{ ref('organisation_aliases') }} al
        on n.name_key = al.name_key
),

aggregated as (
    select
        tenant_id,
        canonical_key,
        arg_max(canonical_name, ingested_at)      as organisation,
        min(occurred_on)                          as first_seen_on,
        max(occurred_on)                          as last_seen_on,
        count(*)                                  as event_count,
        bool_or(alias_applied)                    as alias_applied
    from resolved
    group by tenant_id, canonical_key
),

source_keys as (
    select
        tenant_id,
        canonical_key,
        list(distinct name_key) as source_keys
    from resolved
    group by tenant_id, canonical_key
)

select
    a.tenant_id,
    md5(a.tenant_id || '|' || a.canonical_key) as party_id,
    a.organisation,
    a.canonical_key                            as name_key,
    s.source_keys,
    a.alias_applied,
    a.first_seen_on,
    a.last_seen_on,
    a.event_count
from aggregated a
left join source_keys s
    on a.tenant_id = s.tenant_id and a.canonical_key = s.canonical_key
