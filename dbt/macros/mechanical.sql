{# A retirement is mechanical unless the stated reason is an incident, a driver issue or a ruling. #}
{% macro is_mechanical(reason) -%}
  ({{ reason }} is not null and {{ reason }} not in (
    'Collision', 'Collision damage', 'Accident', 'Spun off', 'Accident damage', 'Withdrew', 'Puncture',
    'Puncture damage', 'Injury', 'Unwell', 'Illness', 'Physical', 'Fatal accident', 'Injured', 'Driver unwell',
    'Illegal skid block wear', 'Car underweight', 'Illegal floor', 'Fuel sample', 'Disqualified', 'Excluded',
    'Received outside assistance', 'Accident on formation lap', 'Did not start', 'Not classified', 'Retired',
    'Fatigue', 'Debris', 'Damage', 'Safety concerns', 'Driver change', 'Eye injury', 'Seat', 'Lost wheel',
    'Spin', 'Ignored red light', 'Illegal brake ducts', 'Illegal rear wing', 'Illegal fuel flow', 'Underweight'))
{%- endmacro %}
