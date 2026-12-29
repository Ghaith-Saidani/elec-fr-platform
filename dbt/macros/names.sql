{# Use the dataset names created by Terraform, without dbt's default prefix. #}
{% macro generate_schema_name(custom_schema_name, node) -%}
    {%- if target.name == 'ci' or custom_schema_name is none -%}
        {{ target.schema }}
    {%- else -%}
        {{ custom_schema_name | trim }}
    {%- endif -%}
{%- endmacro %}

{# CI builds share one dataset, so each run prefixes its tables. #}
{% macro generate_alias_name(custom_alias_name=none, node=none) -%}
    {%- set name = custom_alias_name or node.name -%}
    {%- if target.name == 'ci' -%}
        {{ env_var('CI_PREFIX') }}_{{ name }}
    {%- else -%}
        {{ name }}
    {%- endif -%}
{%- endmacro %}

{% macro drop_ci_tables() %}
    {%- if target.name != 'ci' -%}
        {{ exceptions.raise_compiler_error('drop_ci_tables only runs on the ci target') }}
    {%- endif -%}
    {%- set schema = api.Relation.create(database=target.database, schema=target.schema) -%}
    {%- for relation in adapter.list_relations_without_caching(schema) -%}
        {%- if relation.identifier.startswith(env_var('CI_PREFIX') ~ '_') -%}
            {%- do adapter.drop_relation(relation) -%}
        {%- endif -%}
    {%- endfor -%}
{% endmacro %}
