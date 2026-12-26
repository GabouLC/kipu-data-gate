# Plan de aprendizaje y construcción — Kipu DataGate (`KipuShop`)

> Ritmo: ~5 h por semana. 6 hitos cortos (1–2 semanas cada uno) con enfoque **aprender construyendo**. Cada hito cierra con pruebas verdes (`py -3.12 -m pytest`), una entrada en [bitacora.md](bitacora.md), una decisión `DEC-*.md` si corresponde y **1 publicación técnica en LinkedIn** respaldada por evidencia real del repositorio.

| Hito | Duración aprox. | Aprendo (DAMA / estándar) | Construyo | Lo doy por hecho cuando... | Post de LinkedIn (gancho real) |
|---|---|---|---|---|---|
| **H0 · Fundación** | 1 semana | Gobierno vs. gestión de datos; rueda DAMA; modelos operativos; gobierno como código | `git init` personal (`GabouLC`), `.venv` (`py -3.12`), estructura del repo, `DEC-0001`, `DEC-0002` y CI mínima en GitHub Actions | `pytest` corre en local y en GitHub Actions, `gh auth status` confirma `GabouLC` y el repo base está limpio | «Por qué estoy construyendo un gobierno de datos como código en público con cero datos reales» + diagrama de 4 capas |
| **H1 · KipuShop local** | 1–2 semanas | Arquitectura y modelado: capas, grano, llaves, SCD2 | Generador sintético con `Faker` → DuckDB (`kipushop_raw` con errores inyectados) + `dbt-duckdb` (`kipushop_stg` → `kipushop_marts`) en los 4 dominios | Las pruebas confirman conteos por capa, llaves únicas en marts y que los errores inyectados existen en `raw` | «Cómo diseñar un e-commerce sintético (*KipuShop*) con errores inyectados para probar reglas de gobierno y calidad» |
| **H2 · Registro, Privacidad y Agente 1** | 2 semanas | Metadatos, glosario, seguridad y privacidad (**Ley 29733 + D.S. N.° 016-2024-JUS**) | `catalogo/<dominio>/*.yml`, `glosario.yml`, validador CI *«ninguna columna sin clasificar»*, vistas enmascaradas y **Agente 1 (Documentador y Clasificador sin PII)** | El validador falla con una columna sin etiqueta, el agente acierta en un set etiquetado a mano y las pruebas confirman que nunca lee filas crudas | «Privacidad desde el diseño en CI: cómo un agente clasifica columnas bajo la Ley 29733 sin leer una sola fila de PII» |
| **H3 · Contratos ODCS v3.2.0 y Agente 2** | 2 semanas | Calidad de datos (6 dimensiones DAMA), umbrales y contratos (**ODCS v3.2.0**) | Contratos `contratos/*.yaml` en ODCS v3.2.0 (con bloque `context` para IA, `enum`, `semanticType`), ejecución con `datacontract-cli[duckdb]` + **Agente 2 (Contratos y Calidad)** | El agente detecta los errores inyectados en H1 y la CI bloquea un cambio incompatible en un contrato | «De catálogos en Excel a contratos de datos ODCS v3.2.0: bloqueando cambios incompatibles antes del merge» |
| **H4 · Linaje, Auditoría y Agente 3** | 2 semanas | Integración, linaje de columnas, supervisión humana (**Ley 31814 + D.S. N.° 115-2025-PCM**) | `sqlglot` sobre SQL compilado de `dbt` → eventos **OpenLineage**, `pasaportes/*.json`, `auditoria/log.jsonl` y **Agente 3 (Linaje e Impacto en PR)** | El linaje de 3 columnas de negocio coincide con el trazado a mano y un PR genera comentario automático de impacto + borrador de pasaporte | «Linaje columna a columna y revisión humana en PR: qué sí y qué no le dejo decidir a un agente de IA» |
| **H5 · BigQuery gratis, Visualización y Cierre** | 2 semanas | Portabilidad nube, masking en warehouse, comunicación de valor | Target `dbt-bigquery` en proyecto GCP personal dedicado (alerta USD 1 + `maximum_bytes_billed = 100 MB`) + **BigQuery Policy Tags / Masking** + catálogo estático desde Git (`dbt docs`; OpenMetadata Docker opcional puntual) + video demo 2–3 min + `/revisar-claves` | El mismo modelo corre en DuckDB y en BigQuery gratis con masking activo, verificación de cero secretos y demo grabada de punta a punta | Demo en video de 2–3 min: entra una tabla nueva en *KipuShop* → 3 agentes proponen → compuertas validan → humano aprueba → aterriza con masking en BigQuery |

## Recursos públicos y referencias
- **DAMA-DMBOK2 Revised** (referencia base; opcional CDMP Associate tras completar H4).
- **ODCS v3.2.0** (Bitol / Linux Foundation AI & Data) y `datacontract-cli[duckdb]`.
- **OpenLineage** y **SQLGlot** (documentación oficial).
- **Ley N.° 29733** y **D.S. N.° 016-2024-JUS** (vigente desde el 30 mar 2025; derogó el D.S. 003-2013-JUS).
- **Ley N.° 31814** y **D.S. N.° 115-2025-PCM** (publicado el 9 sep 2025; principios de privacidad, derechos de autor y supervisión humana).
- **Skills útiles de GitHub (evaluar instalación antes de H3):** `datacontract/datacontract-skills` (ODCS) y `duckdb/duckdb-skills` (opcional).

## Preguntas de entrevista que este proyecto te deja responder con evidencia real
- ¿Cómo implementas gobierno de datos federado sin volverlo burocracia?
- ¿Qué dejas proponer a un agente de IA y qué debe aprobar siempre un humano? ¿Cómo lo auditas?
- ¿Cómo evitas que un agente de IA acceda a datos personales (PII)?
- ¿Qué es un contrato de datos ODCS v3.2.0 y cómo bloqueas un *breaking change* en CI/CD?
- ¿Cómo aterrizas la Ley 29733 (D.S. 016-2024-JUS) y la Ley 31814 (D.S. 115-2025-PCM) en controles técnicos concretos?
