with deduplicado as (
    select
        trim(cliente_id) as cliente_id,
        trim(dni) as dni,
        trim(nombre_completo) as nombre_completo,
        lower(trim(email)) as email,
        trim(telefono) as telefono,
        trim(ciudad) as ciudad,
        trim(direccion) as direccion,
        lower(trim(segmento)) as segmento,
        cast(updated_at as timestamp) as updated_at,
        cast(created_at as timestamp) as created_at,
        row_number() over (
            partition by trim(cliente_id), cast(updated_at as timestamp)
            order by created_at asc
        ) as rn
    from {{ source('kipushop_raw', 'clientes') }}
)

select
    cliente_id,
    dni,
    nombre_completo,
    email,
    telefono,
    ciudad,
    direccion,
    segmento,
    updated_at,
    created_at,
    regexp_matches(coalesce(dni, ''), '^[0-9]{8}$') as es_dni_valido,
    regexp_matches(coalesce(email, ''), '^[^@\s]+@[^@\s]+\.[^@\s]+$') as es_email_valido
from deduplicado
where rn = 1
