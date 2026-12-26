-- Dimensión de clientes con SCD Tipo 2 (preserva historial de ciudad y dirección).
-- Grano: 1 fila por versión histórica de cliente (cliente_sk único).

with validos as (
    select *
    from {{ ref('stg_clientes') }}
    where es_dni_valido
      and es_email_valido
),
versionado as (
    select
        cliente_id,
        dni,
        nombre_completo,
        email,
        telefono,
        ciudad,
        direccion,
        segmento,
        created_at,
        updated_at as valido_desde,
        lead(updated_at) over (
            partition by cliente_id
            order by updated_at asc
        ) as valido_hasta,
        row_number() over (
            partition by cliente_id
            order by updated_at asc
        ) as version_num
    from validos
)

select
    md5(cliente_id || '|' || cast(valido_desde as varchar)) as cliente_sk,
    cliente_id,
    version_num,
    dni,
    nombre_completo,
    email,
    telefono,
    ciudad,
    direccion,
    segmento,
    created_at,
    valido_desde,
    valido_hasta,
    (valido_hasta is null) as es_actual
from versionado
