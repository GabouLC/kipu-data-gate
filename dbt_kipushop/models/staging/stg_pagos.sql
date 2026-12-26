with base as (
    select
        trim(pago_id) as pago_id,
        trim(pedido_id) as pedido_id,
        cast(fecha_pago as timestamp) as fecha_pago,
        lower(trim(metodo_pago)) as metodo_pago,
        lower(trim(estado_pago)) as estado_pago,
        cast(monto_pagado as double) as monto_pagado
    from {{ source('kipushop_raw', 'pagos') }}
)

select
    pg.pago_id,
    pg.pedido_id,
    pg.fecha_pago,
    pg.metodo_pago,
    pg.estado_pago,
    pg.monto_pagado,
    (pg.monto_pagado > 0) as es_monto_valido,
    (p.fecha_pedido is not null and pg.fecha_pago >= p.fecha_pedido) as es_fecha_pago_valida
from base as pg
left join {{ ref('stg_pedidos') }} as p
    on pg.pedido_id = p.pedido_id
