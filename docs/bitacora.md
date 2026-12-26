# Bitácora de aprendizaje

Una entrada por hito: qué aprendí, qué me costó y qué haría distinto.

| Fecha | Hito | Qué aprendí | Qué me costó | Qué haría distinto |
|---|---|---|---|---|
| 2026-12-25 | H0 | Diferencia entre gobierno y gestión (DAMA-DMBOK2), modelo federado, segregación de funciones (dueño/privacidad vs. ingeniero en PRs) y arquitectura híbrida USD 0 (`Kipu DataGate` sobre `KipuShop`). | Definir un nombre que una el dominio sintético con el enfoque de compuertas y separar qué es gratis vs. de pago en GCP. | Dejar la carpeta renombrada y las cuentas personales (`GabouLC` y GCP personal) verificadas desde el minuto uno. |
| 2026-12-26 | H1 | Capas `raw → stg → marts`, grano único, SCD Tipo 2 en `dim_clientes_scd2` y agregación previa de `pagos` para evitar *fan-out* en `fct_pedidos`. | Verificar el comportamiento exacto de `dbt-duckdb` con perfiles sin credenciales y probar todos los errores inyectados en `kipushop_raw`. | Mantener semilla fija (`seed=42`) y `tmp_path` en `pytest` para que H1 corra reproducible en local y en CI. |
| 2026-12-26 | H2 | Diferencia entre catálogo y glosario, distinción legal entre dato personal (DNI, email, teléfono) y dato sensible (Art. 2.5 Ley 29733: ingresos, salud, biometría), compuerta anti-PII sin clasificar y perfilado agregado sin filas crudas para el Agente 1. | Diseñar `ColumnProfile` con `extra="forbid"` para garantizar por contrato que ningún valor PII salga de DuckDB hacia el agente. | Probar siempre los guardrails con tests negativos explícitos (columna `fecha_nacimiento` sin declarar y `sample_values` rechazado). |
