-- Gesetzgebungs- und andere Vorgänge
with src as ({{ raw_dip('vorgang') }})
select
    id::bigint                                   as vorgang_id,
    payload ->> 'titel'                          as titel,
    payload ->> 'vorgangstyp'                    as vorgangstyp,
    payload ->> 'typ'                            as typ,
    (payload ->> 'wahlperiode')::int             as wahlperiode,
    payload ->> 'beratungsstand'                 as beratungsstand,
    try_cast(payload ->> 'datum' as date)        as datum,
    (payload -> 'initiative')::varchar[]         as initiative,
    (payload -> 'sachgebiet')::varchar[]         as sachgebiet,
    payload ->> 'abstract'                       as abstract,
    try_cast(aktualisiert as timestamptz)        as aktualisiert,
    _extracted_at
from src
