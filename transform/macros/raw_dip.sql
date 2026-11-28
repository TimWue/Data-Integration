{#
  Liest einen Stream aus dem Parquet-Lake und dedupliziert:
  pro ID gewinnt die neueste Version (aktualisiert, dann Extraktionszeit).
#}
{% macro raw_dip(stream) %}
    {%- set lake = env_var('DATAPLATFORM_LAKE_PATH', '../data/lake') -%}
    {%- set pattern = lake ~ '/raw/dip/' ~ stream ~ '/**/*.parquet' -%}
    {%- set has_files = true -%}
    {%- if execute -%}
        {%- set has_files = run_query("select count(*) from glob('" ~ pattern ~ "')").columns[0].values()[0] > 0 -%}
    {%- endif -%}
    {%- if not has_files %}
    -- Noch keine Daten für Stream '{{ stream }}' im Lake: leere Relation mit gleichem Schema
    select
        null::varchar     as id,
        null::json        as payload,
        null::varchar     as aktualisiert,
        null::varchar     as _run_id,
        null::timestamptz as _extracted_at
    where false
    {%- else %}
    select
        id,
        payload::json as payload,
        aktualisiert,
        _run_id,
        _extracted_at
    from read_parquet('{{ lake }}/raw/dip/{{ stream }}/**/*.parquet', hive_partitioning = true, union_by_name = true)
    qualify row_number() over (
        partition by id
        order by try_cast(aktualisiert as timestamptz) desc nulls last, _extracted_at desc
    ) = 1
    {%- endif %}
{% endmacro %}

{# Schemas ohne Target-Präfix: staging / marts statt main_staging #}
{% macro generate_schema_name(custom_schema_name, node) -%}
    {{ custom_schema_name if custom_schema_name else target.schema }}
{%- endmacro %}
