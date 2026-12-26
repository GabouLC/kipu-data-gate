{{ config(materialized='view') }}

-- Vista analítica enmascarada de clientes (Ley N.° 29733 / D.S. N.° 016-2024-JUS).
-- Oculta o anonimiza todas las columnas clasificadas como 'personal' en el catálogo.

select
    cliente_sk,
    cliente_id,
    version_num,
    '******' || right(dni, 2) as dni_enmascarado,
    substr(sha256(nombre_completo), 1, 12) as nombre_hash,
    '***@' || split_part(email, '@', 2) as email_enmascarado,
    '******' || right(telefono, 3) as telefono_enmascarado,
    ciudad,
    '[REDACTADO]' as direccion_redactada,
    segmento,
    created_at,
    valido_desde,
    valido_hasta,
    es_actual
from {{ ref('dim_clientes_scd2') }}
