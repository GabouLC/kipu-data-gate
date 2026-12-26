# Arquitectura — Kipu DataGate (`kipu-data-gate`)

## Principios
1. **Los agentes proponen y las personas deciden.** Todo lo que produce un agente entra en estado `propuesta` dentro de un Pull Request.
2. **Compuertas automáticas antes del merge:** la CI verifica el 100 % de lo mecánico (esquema, contrato ODCS, etiquetas PII, pruebas de calidad, secretos); el humano revisa el juicio (dueño, sensibilidad, umbrales y certificación).
3. **Git es la fuente de verdad:** catálogo, glosario, contratos ODCS, reglas y decisiones viven versionados en Git. Los catálogos visuales consumen artefactos generados desde Git/dbt.
4. **Modelo federado:** cada dominio de **KipuShop** (`clientes`, `pedidos`, `pagos`, `envios`) tiene un dueño que decide; el estándar central vive en las compuertas.
5. **Privacidad desde el diseño (Ley N.° 29733 / D.S. N.° 016-2024-JUS):** ninguna columna pasa CI sin etiqueta de sensibilidad, y **ningún agente lee filas crudas con PII** — solo esquemas, tipos y perfiles estadísticos agregados.
6. **Portabilidad y costo USD 0:** todo el núcleo corre en local y GitHub Actions con DuckDB; el mismo proyecto `dbt` soporta despliegue gratuito en BigQuery Free Tier + Policy Tags / Dynamic Data Masking.

## Las 4 capas

| Capa | Qué guarda / resuelve | Implementación exacta (USD 0) |
|---|---|---|
| **1. Registro** | Datasets, columnas, dueños, dominios y glosario de negocio | `catalogo/<dominio>/*.yml` y `glosario.yml` en Git. Vista ligera con `dbt docs` + sitio estático (OpenMetadata Docker opcional puntual en H5). |
| **2. Reglas y contratos** | Estándar de nombres, privacidad PII, contratos de datos, calidad y linaje | Validador Python, contratos **ODCS v3.2.0** (`contratos/*.yaml` + `datacontract-cli[duckdb]`), `dbt test`, `sqlglot` → **OpenLineage**, GitHub Actions CI y BigQuery Policy Tags + Masking en GCP. |
| **3. Plano de control** | Pasaporte por dataset, certificación, decisiones y trazabilidad de IA | `pasaportes/*.json`, `docs/decisiones/DEC-*.md` y `auditoria/log.jsonl` (alineado a supervisión humana del D.S. N.° 115-2025-PCM). |
| **4. Agentes HITL** | Proponer metadatos, clasificación PII, reglas ODCS y análisis de impacto en PR | 3 agentes deterministas en Python + skills locales (fase 1, costo USD 0 en APIs). Fase 2 opcional con LangGraph previa estimación de costo. |

## Los 3 agentes *human-in-the-loop* (cero PII)

| Agente | Disparador | Entrada permitida (sin filas PII) | Entrega (`propuesta`) | Quién decide |
|---|---|---|---|---|
| **1. Documentador y Clasificador** | Tabla o columna nueva sin metadatos/etiqueta | DDL, nombres de columnas, tipos y perfil agregado (% nulos, cardinalidad, % coincidencia regex DNI/email/teléfono) | Descripción, término de glosario, nivel de sensibilidad (`publico`, `interno`, `personal`, `sensible`) y bloque `context` ODCS v3.2.0 | Dueño del dominio y Privacidad |
| **2. Contratos y Calidad** | Cambio de esquema o contrato nuevo/editado | Contrato ODCS vigente, esquema real DuckDB y estadísticas agregadas | Reglas `quality` en ODCS v3.2.0, tests `dbt`, alerta de *breaking changes* y resultado de prueba en seco | Dueño del dominio (umbrales) |
| **3. Linaje e Impacto (Expediente PR)** | Pull Request con cambios SQL / modelos `dbt` | SQL compilado de `dbt`, grafo `sqlglot` → OpenLineage y salidas de CI | Comentario en el PR con columnas impactadas, borrador de pasaporte JSON y plantilla `DEC-*.md` | Revisor independiente (`CODEOWNERS`) |

## Flujo de punta a punta

```text
Cambio en rama (nuevo dataset o SQL en KipuShop)
  → Agente 1 (Documentador y Clasificador sin PII)
  → Agente 2 (Contrato ODCS v3.2.0 + prueba en seco)
  → GitHub Actions CI (validador YAML + sin PII sin clasificar + dbt build + datacontract test + secretos)
  → Agente 3 (Linaje SQLGlot/OpenLineage + Expediente en PR)
  → Aprobación humana (CODEOWNERS) + registro en auditoria/log.jsonl
  → Merge + publicación (DuckDB / BigQuery Free Tier con Policy Tags + catálogo)
```

## Mapa GCP personal vs. herramientas fuera de GCP (USD 0)

- **En GCP (cuenta personal dedicada, sin mezclar con proyectos universitarios o laborales):**
  - **BigQuery** (target `--target bq` de `dbt-bigquery`, dentro del Free Tier de 10 GiB/mes y 1 TiB/mes, con `maximum_bytes_billed = 100 MB` y alerta de presupuesto en USD 1).
  - **BigQuery Policy Tags + Dynamic Data Masking** (enmascaramiento real de columnas `personal`/`sensible` sin costo adicional de licencia).
  - **Apagados a propósito (evitar cargos):** `Dataplex AutoDQ`, `Dataplex Data Lineage`, `Cloud DLP` y `Gemini Data Insights`.
- **Fuera de GCP (local y GitHub, 100 % portable):**
  - `DuckDB` + `dbt-duckdb`, `Faker`, `datacontract-cli` (ODCS v3.2.0), `sqlglot`, `openlineage-python`, GitHub Actions CI/CD, los 3 agentes y el catálogo estático.

## Dominio sintético: KipuShop

E-commerce peruano ficticio con 4 dominios:
- **`clientes`:** registro de clientes, DNI sintético, email, teléfono, dirección y historial SCD2.
- **`pedidos`:** órdenes, estado, canal, montos y relación con clientes.
- **`pagos`:** transacciones, medio de pago, reembolsos y validación de montos.
- **`envios`:** despachos, operador logístico, fechas prometidas vs. reales y estado de entrega.

Capas de datos: `kipushop_raw` (con errores inyectados a propósito: nulos, duplicados, montos negativos, fechas imposibles y DNI mal formados) → `kipushop_stg` → `kipushop_marts` (más vistas enmascaradas para consumo analítico).
