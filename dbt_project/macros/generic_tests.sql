{#- Fails for every row whose value falls outside [min_value, max_value]. Nulls are ignored
    (pair with not_null where nulls are not allowed). inclusive=false makes bounds exclusive. -#}
{% test value_between(model, column_name, min_value=none, max_value=none, inclusive=true) %}
select *
from {{ model }}
where {{ column_name }} is not null
  and (
    {% if min_value is not none -%}
      {{ column_name }} {{ '<' if inclusive else '<=' }} {{ min_value }}
    {%- else -%} false {%- endif %}
    or
    {% if max_value is not none -%}
      {{ column_name }} {{ '>' if inclusive else '>=' }} {{ max_value }}
    {%- else -%} false {%- endif %}
  )
{% endtest %}

{#- Primary-key style uniqueness across several columns (composite grain). -#}
{% test unique_combination_of_columns(model, combination_of_columns) %}
select
    {{ combination_of_columns | join(', ') }},
    count(*) as n_records
from {{ model }}
group by {{ combination_of_columns | join(', ') }}
having count(*) > 1
{% endtest %}
