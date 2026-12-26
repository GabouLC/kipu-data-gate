# DEC-0002 · Arquitectura híbrida costo USD 0 y MVP de 3 agentes HITL sin PII

- **Estado:** aceptada
- **Fecha:** 2026-12-25
- **Decide:** Gabriel

## Contexto
El borrador inicial contemplaba 8 agentes y evaluaba mover el ecosistema a GCP, pero:
1. 8 agentes es sobredimensionado para un ritmo de ~5 h/semana y diluye el valor de un MVP demostrable.
2. En Google Cloud, servicios como Dataplex Auto Data Quality, Dataplex Data Lineage (Premium Processing), Cloud DLP y Gemini Data Insights cobran desde el primer uso sin capa gratuita.
3. El proyecto debe ser clonable y verificable por cualquier persona en local sin tarjeta ni cuenta de nube, y a la vez demostrar integración real en GCP a costo USD 0.

## Decisión
1. **Nombre del proyecto:** `kipu-data-gate` (*Kipu DataGate — Gobierno de datos como código para KipuShop: agentes proponen en cada PR, personas aprueban*).
2. **Arquitectura híbrida USD 0:**
   - **Núcleo portable (local y GitHub Actions):** `DuckDB` + `dbt-duckdb` + `datacontract-cli[duckdb]` (ODCS v3.2.0) + `sqlglot` → `openlineage-python` + validador de privacidad y CI gratuita en repo público.
   - **Despliegue real en GCP (H5):** `dbt-bigquery` + **BigQuery Policy Tags y Dynamic Data Masking** sobre un proyecto personal nuevo dedicado, protegido con alerta de presupuesto en USD 1, `maximum_bytes_billed = 100 MB` y *dry run* obligatorio.
   - **Servicios GCP excluidos a propósito:** `Dataplex AutoDQ`, `Dataplex Data Lineage`, `Cloud DLP` y `Gemini Data Insights`.
3. **Alcance de agentes:** exactamente **3 agentes *human-in-the-loop*** (Documentador/Clasificador, Contratos/Calidad y Linaje/Expediente PR) que nunca leen filas crudas con PII y en fase 1 corren con Python determinista + skills locales (USD 0 en APIs).
4. **Catálogo visual:** `dbt docs` + catálogo estático generado desde Git como vista principal liviana; OpenMetadata en Docker queda como demo puntual opcional en H5 debido al límite de 16 GB de RAM de la PC local.

## Consecuencias
- Costo operativo real de **USD 0** durante todo el proyecto (H0 a H5).
- No hace falta vincular tarjeta en GCP hasta llegar a H5 (manteniendo intacta la posibilidad del Free Trial de 90 días cuando toque el despliegue en BigQuery).
- El MVP es realista en 6 hitos cortos publicables en LinkedIn.
