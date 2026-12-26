-- Hecho de envíos con grano: 1 fila por envio_id válido.

select
    e.envio_id,
    e.pedido_id,
    e.operador_logistico,
    e.ciudad_destino,
    e.fecha_despacho,
    e.fecha_prometida,
    e.fecha_entrega_real,
    e.estado_envio,
    datediff('day', e.fecha_despacho, e.fecha_entrega_real) as dias_entrega,
    (e.fecha_entrega_real <= e.fecha_prometida) as cumplio_promesa
from {{ ref('stg_envios') }} as e
inner join {{ ref('fct_pedidos') }} as p
    on e.pedido_id = p.pedido_id
where e.tiene_operador
  and e.es_fecha_entrega_valida
