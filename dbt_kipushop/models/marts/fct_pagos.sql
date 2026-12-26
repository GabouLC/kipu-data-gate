-- Hecho de pagos con grano: 1 fila por pago_id válido.

select
    pg.pago_id,
    pg.pedido_id,
    pg.fecha_pago,
    pg.metodo_pago,
    pg.estado_pago,
    pg.monto_pagado
from {{ ref('stg_pagos') }} as pg
inner join {{ ref('fct_pedidos') }} as p
    on pg.pedido_id = p.pedido_id
where pg.es_monto_valido
  and pg.es_fecha_pago_valida
