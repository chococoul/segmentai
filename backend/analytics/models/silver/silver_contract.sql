with contracts as (
    select * from {{ ref('stg_contracts') }}
),

parties as (
    select tenant_id, name_key, party_id
    from {{ ref('silver_party_alias') }}
)

select
    md5(c.tenant_id || '|' || c.contract_source_id::varchar) as contract_id,
    c.tenant_id,
    c.contract_source_id,
    p.party_id,
    c.organisation,
    c.type,
    c.objet,
    c.date_debut,
    c.date_fin,
    c.jours_preavis,
    c.statut,
    c.valeur_totale,
    c.source_valeur,
    c.renouvellement,
    c.proprietaire,
    c.note,
    c.jobs_12m,
    c.tenders_12m,
    c.taux_consommation,
    c.confidentiel,
    c.importe_le,
    p.party_id is not null as is_attached
from contracts c
left join parties p
    on c.tenant_id = p.tenant_id
   and {{ name_key('c.organisation') }} = p.name_key
