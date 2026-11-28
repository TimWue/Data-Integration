-- Drucksachen (Gesetzentwürfe, Anträge, Anfragen, ...)
with src as ({{ raw_dip('drucksache') }})
select
    id::bigint                                   as drucksache_id,
    payload ->> 'dokumentnummer'                 as dokumentnummer,
    payload ->> 'drucksachetyp'                  as drucksachetyp,
    payload ->> 'titel'                          as titel,
    payload ->> 'herausgeber'                    as herausgeber,
    (payload ->> 'wahlperiode')::int             as wahlperiode,
    try_cast(payload ->> 'datum' as date)        as datum,
    payload -> 'fundstelle' ->> 'pdf_url'        as pdf_url,
    try_cast(aktualisiert as timestamptz)        as aktualisiert,
    _extracted_at
from src
