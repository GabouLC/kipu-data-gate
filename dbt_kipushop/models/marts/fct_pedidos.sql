-- Hecho de pedidos con grano garantizado: 1 fila por pedido_id válido.
-- Agrega pagos al grano de pedido_id ANTES del JOIN para evitar fan-out de ventas
-- y enlaza la versión histórica vigente de dim_clientes_scd2 en la fecha del pedido.

with pedidos_validos as (
    select *
    from {{ ref('stg_pedidos') }}
    where es_monto_valido
      and tiene_cliente_valido
),
pagos_por_pedido as (
    select
        pedido_id,
        count(*) as intentos_pago,
        sum(case when estado_pago = 'aprobado' then monto_pagado else 0.0 end) as monto_aprobado,
        max(case when estado_pago = 'aprobado' then 1 else 0 end) = 1 as tiene_pago_aprobado
    from {{ ref('stg_pagos') }}
    where es_monto_valido
      and es_fecha_pago_valida
    group by pedido_id
),
con_cliente_scd2 as (
    select
        p.pedido_id,
        p.cliente_id,
        c.cliente_sk,
        c.ciudad as ciudad_cliente_en_pedido,
        p.fecha_pedido,
        p.canal,
        p.estado_pedido,
        p.moneda,
        p.monto_total,
        coalesce(pg.intentos_pago, 0) as intentos_pago,
        coalesce(pg.monto_aprobado, 0.0) as monto_aprobado,
        coalesce(pg.tiene_pago_aprobado, false) as tiene_pago_aprobado,
        row_number() over (
            partition by p.pedido_id
            order by
                case
                    when p.fecha_pedido >= c.valido_desde
                     and (c.valido_hasta is null or p.fecha_pedido < c.valido_hasta)
                    then 0
                    else 1
                end asc,
                c.valido_desde asc
        ) as match_rank
    from pedidos_validos as p
    inner join {{ ref('dim_clientes_scd2') }} as c
        on p.cliente_id = c.cliente_id
    left join pagos_por_pedido as pg
        on p.pedido_id = pg.pedido_id
)

select
    pedido_id,
    cliente_id,
    cliente_sk,
    ciudad_cliente_en_pedido,
    fecha_pedido,
    canal,
    estado_pedido,
    moneda,
    monto_total,
    intentos_pago,
    monto_aprobado,
    tiene_pago_aprobado
from con_cliente_scd2
where match_rank = 1
