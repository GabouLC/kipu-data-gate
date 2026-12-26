with base as (
    select
        trim(envio_id) as envio_id,
        trim(pedido_id) as pedido_id,
        trim(operador_logistico) as operador_logistico,
        trim(ciudad_destino) as ciudad_destino,
        cast(fecha_despacho as timestamp) as fecha_despacho,
        cast(fecha_prometida as timestamp) as fecha_prometida,
        cast(fecha_entrega_real as timestamp) as fecha_entrega_real,
        lower(trim(estado_envio)) as estado_envio
    from {{ source('kipushop_raw', 'envios') }}
)

select
    envio_id,
    pedido_id,
    operador_logistico,
    ciudad_destino,
    fecha_despacho,
    fecha_prometida,
    fecha_entrega_real,
    estado_envio,
    (operador_logistico is not null and operador_logistico <> '') as tiene_operador,
    (fecha_entrega_real >= fecha_despacho) as es_fecha_entrega_valida
from base
