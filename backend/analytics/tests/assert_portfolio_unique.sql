-- Une organisation ne doit pas apparaître deux fois dans le portefeuille
-- pour le même tenant (la clé est le couple tenant_id / party_id).
select tenant_id, party_id, count(*) as occurrences
from {{ ref('mart_portfolio') }}
group by tenant_id, party_id
having count(*) > 1
