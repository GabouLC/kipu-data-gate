with deduplicado as (
    select
        trim(pedido_id) as pedido_id,
        trim(cliente_id) as cliente_id,
        cast(fecha_pedido as timestamp) as fecha_pedido,
        lower(trim(canal)) as canal,
        lower(trim(estado_pedido)) as estado_pedido,
        upper(trim(moneda)) as moneda,
        cast(monto_total as double) as monto_total,
        cast(created_at as timestamp) as created_at,
        row_number() over (
            partition by trim(pedido_id)
            order by created_at asc
        ) as rn
    from {{ source('kipushop_raw', 'pedidos') }}
),
clientes_validos as (
    select distinct cliente_id
    from {{ ref('stg_clientes') }}
)

select
    p.pedido_id,
    p.cliente_id,
    p.fecha_pedido,
    p.canal,
    p.estado_pedido,
    p.moneda,
    p.monto_total,
    p.created_at,
    (p.monto_total > 0) as es_monto_valido,
    (c.cliente_id is not null) as tiene_cliente_valido
from deduplicado as p
left join clientes_validos as c
    on p.cliente_id = c.cliente_id
where p.rn = 1
