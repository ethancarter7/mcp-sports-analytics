{% test valid_fight_metrics(model) %}
select *
from {{ model }}
where knockdowns < 0 or submission_attempts < 0 or reversals < 0 or control_seconds < 0
{% for metric in ['sig_str', 'total_str', 'takedowns', 'head', 'body', 'leg', 'distance', 'clinch', 'ground'] %}
    or {{ metric }}_landed < 0
    or {{ metric }}_attempted < 0
    or {{ metric }}_landed > {{ metric }}_attempted
{% endfor %}
{% endtest %}
