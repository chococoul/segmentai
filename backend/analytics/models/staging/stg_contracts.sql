{% set lake = var('lake', '../data/lake') %}

select
    coalesce(tenant_id, 'malibaara')        as tenant_id,
    id                                      as contract_source_id,
    nom_contrat,
    organisation,
    type,
    objet,
    try_cast(date_debut as date)            as date_debut,
    try_cast(date_fin as date)              as date_fin,
    null::integer                           as jours_preavis,
    try_cast(valeur_estimee as decimal(14,2)) as valeur_totale,
    source_valeur,
    statut,
    null::text                              as renouvellement,
    null::text                              as proprietaire,
    note,
    try_cast(jobs_12m as integer)           as jobs_12m,
    try_cast(tenders_12m as integer)        as tenders_12m,
    try_cast(taux_consommation as integer)  as taux_consommation,
    try_cast(confidentiel as boolean)       as confidentiel,
    try_cast(importe_le as timestamp)       as importe_le
from read_parquet('{{ lake }}/operational/contrats.parquet')
