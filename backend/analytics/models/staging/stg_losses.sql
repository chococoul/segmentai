{% set lake = var('lake', '../data/lake') %}

select
    coalesce(tenant_id, 'malibaara')    as tenant_id,
    id,
    organisation                        as party_name,
    try_cast(loss_date as date)         as loss_date,
    reason
from read_parquet('{{ lake }}/operational/client_loss_history.parquet')
