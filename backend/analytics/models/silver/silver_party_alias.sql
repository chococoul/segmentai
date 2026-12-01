{# Table de correspondance graphie brute -> partie canonique.

   Elle permet aux événements, contrats et interactions de se rattacher à la
   même partie, même lorsque le site a utilisé un alias. #}
with parties as (
    select tenant_id, party_id, organisation, name_key, source_keys
    from {{ ref('silver_party') }}
),

exploded as (
    select tenant_id, party_id, organisation, unnest(source_keys) as name_key
    from parties
),

canonical as (
    select tenant_id, party_id, organisation, name_key
    from parties
)

select distinct tenant_id, name_key, party_id, organisation
from (
    select * from exploded
    union all
    select * from canonical
)
