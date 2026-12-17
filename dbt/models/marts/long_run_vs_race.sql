-- Did Friday tell the truth? Each driver's long-run pace (his longest run of the weekend, fastest on ties)
-- next to his actual race pace. Gaps are % to the best driver of each measure.
with ranked as (
    select *, row_number() over (partition by race_key, driver order by laps desc, med_s) as k
    from {{ ref('practice_long_runs') }}
),
lr as (select * from ranked where k = 1),
lr2 as (
    select *, (med_s / min(med_s) over (partition by race_key) - 1) * 100 as lr_gap_pct
    from lr
)
select lr2.year, lr2.round, lr2.race_key, lr2.driver, lr2.team, lr2.session as lr_session, lr2.compound as lr_compound,
       lr2.laps as lr_laps, lr2.med_s as lr_med_s, lr2.deg_s_per_lap as lr_deg, lr2.lr_gap_pct,
       p.med_s as race_med_s, p.pace_gap_pct as race_gap_pct, p.representative as race_representative,
       rank() over (partition by lr2.race_key order by lr2.lr_gap_pct) as lr_rank,
       case when p.pace_gap_pct is not null and p.representative
            then rank() over (partition by lr2.race_key order by case when p.representative then p.pace_gap_pct end nulls last) end as race_rank
from lr2
left join {{ ref('race_pace') }} p using (race_key, driver)
