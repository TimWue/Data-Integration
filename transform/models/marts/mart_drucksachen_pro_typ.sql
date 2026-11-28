-- Drucksachen je Wahlperiode und Typ
select
    wahlperiode,
    drucksachetyp,
    count(*)    as anzahl,
    min(datum)  as erste,
    max(datum)  as letzte
from {{ ref('stg_dip__drucksache') }}
group by all
order by wahlperiode, anzahl desc
