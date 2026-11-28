-- Anzahl Vorgänge je Monat, Vorgangstyp und Initiative
with vorgang as (
    select * from {{ ref('stg_dip__vorgang') }}
),
exploded as (
    select
        date_trunc('month', datum)::date as monat,
        wahlperiode,
        vorgangstyp,
        unnest(case when initiative is null or len(initiative) = 0 then ['(ohne)'] else initiative end) as initiative,
        vorgang_id
    from vorgang
    where datum is not null
)
select
    monat,
    wahlperiode,
    vorgangstyp,
    initiative,
    count(distinct vorgang_id) as anzahl_vorgaenge
from exploded
group by all
order by monat, anzahl_vorgaenge desc
