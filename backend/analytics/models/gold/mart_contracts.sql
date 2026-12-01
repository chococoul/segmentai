with contracts as (
    select * from {{ ref('silver_contract') }}
)

select
    tenant_id,
    contract_id,
    party_id,
    organisation,
    type,
    objet,
    date_debut,
    date_fin,
    jours_preavis,
    statut,
    valeur_totale,
    source_valeur,
    renouvellement,
    proprietaire,
    jobs_12m,
    tenders_12m,
    taux_consommation,
    date_diff('day', current_date, date_fin)::integer as days_to_end,
    case
        when date_fin is null then 'sans date'
        when date_fin < current_date then 'expiré'
        when date_fin <= current_date + 30 then 'J-30'
        when date_fin <= current_date + 60 then 'J-60'
        when date_fin <= current_date + 90 then 'J-90'
        else 'au-delà de 90 j'
    end as echeance_palier,
    current_timestamp as updated_at
from contracts
