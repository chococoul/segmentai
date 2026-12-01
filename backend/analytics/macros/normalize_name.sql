{#
  Clé de rapprochement d'un nom d'organisation.

  Même règle que `organisation_identity.normalize_key` : accents retirés,
  casse ignorée, espaces réduits. Elle vit dans un macro pour qu'aucun modèle
  ne réimplémente une variante.
#}
{% macro name_key(expression) -%}
lower(trim(regexp_replace(strip_accents(trim({{ expression }})), '\s+', ' ', 'g')))
{%- endmacro %}
