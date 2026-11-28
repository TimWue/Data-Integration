-- Personen (Abgeordnete u. a.)
with src as ({{ raw_dip('person') }})
select
    id::bigint                                   as person_id,
    payload ->> 'vorname'                        as vorname,
    payload ->> 'nachname'                       as nachname,
    payload ->> 'titel'                          as anzeigename,
    payload ->> 'namenszusatz'                   as namenszusatz,
    payload ->> 'typ'                            as typ,
    payload -> 'person_roles' -> 0 ->> 'fraktion' as fraktion,
    (payload -> 'wahlperiode')::int[]            as wahlperioden,
    try_cast(aktualisiert as timestamptz)        as aktualisiert,
    _extracted_at
from src
