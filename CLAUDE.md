# CLAUDE.md: kipu-data-gate (proyecto personal)

## Qué es
Proyecto personal de Gabriel para **aprender gobierno de datos construyendo** y mostrarlo como portafolio público en GitHub (`GabouLC/kipu-data-gate`) y LinkedIn: **Kipu DataGate**, un sistema de gobierno de datos como código donde 3 agentes de IA proponen en cada PR y las personas aprueban, sobre un e-commerce peruano ficticio (**KipuShop**) con datos 100 % sintéticos.

## Reglas duras de este proyecto
- **Solo datos sintéticos** (generados con Faker o a mano). Nunca datos, nombres, reglas, códigos, documentos ni conectores laborales. Nada de MCP corporativos, nada de Drive corporativo, nada de repositorios corporativos.
- No leas ni copies archivos fuera de esta carpeta, salvo los que Gabriel indique de forma explícita. Las carpetas laborales están prohibidas siempre. Si Gabriel pega algo que parece interno, detente y pregúntale.
- Usa **solo estándares públicos** (DAMA-DMBOK2, ODCS v3.2.0, OpenLineage, documentación pública de DuckDB, dbt, BigQuery y OpenMetadata, y normativa pública peruana).
- **Identidad personal obligatoria:**
  - GitHub: cuenta **`GabouLC`** (`gh auth status` debe mostrar `GabouLC` activa antes de cualquier push) y `git config --local` con nombre y correo personal.
  - GCP: cuenta personal (`<cuenta-personal-gcp>`) en un proyecto dedicado (sin mezclar con `dq-center-gabou`).
  - Antes de cualquier push: revisar secretos (`/revisar-claves`) y esperar el OK explícito de Gabriel.
- **Costo USD 0 estricto:**
  - Nada que cueste dinero sin aviso y estimado previo.
  - En BigQuery: siempre `maximum_bytes_billed = 100 MB` + *dry run* previo.
  - **APIs apagadas a propósito en GCP:** `Dataplex AutoDQ`, `Dataplex Data Lineage`, `Cloud DLP` y `Gemini Data Insights` (sin capa gratuita).
- Antes de instalar paquetes, skills o herramientas, explica qué son, de dónde salen y si corren en segundo plano, y espera el OK.

## Modo aprendizaje (cómo trabajamos cada hito)
1. **Concepto:** explica el tema del hito en lenguaje simple con su referencia pública (DMBOK, ODCS, normativa). Máximo una pantalla.
2. **Chequeo:** 2 o 3 preguntas cortas a Gabriel antes de construir. Si falla alguna, repasa solo eso.
3. **Construcción:** pasos pequeños y verificables. Gabriel revisa cada pieza; no generes un hito entero de golpe.
4. **Prueba:** cada hito cierra con pruebas reales que pasan (`py -3.12 -m pytest`) y evidencia pegada.
5. **Registro:** una decisión en `docs/decisiones/DEC-*.md` si aplica, y una entrada en `docs/bitacora.md`.

## Entorno y stack (se instala por hito, con OK previo)
- Windows 11 Pro, PowerShell 5.1 y Git Bash. Python **`py -3.12`** (nunca 3.14). Entorno virtual en `.venv`.
- **Núcleo local / CI (H0–H4):** `pytest`, `Faker`, `PyYAML`, `pydantic`, `duckdb`, `dbt-core`, `dbt-duckdb`, `datacontract-cli[duckdb]` (ODCS v3.2.0), `sqlglot`, `openlineage-python`.
- **Capa nube GCP gratis (H5):** `dbt-bigquery` + BigQuery Policy Tags y Dynamic Data Masking (en proyecto personal dedicado con alerta de presupuesto de USD 1).
- **Catálogo visual (H5):** `dbt docs` + catálogo estático generado desde Git (OpenMetadata en Docker solo opcional puntual por límite de 16 GB de RAM).
- **Agentes (fase 1):** Python determinista + skills locales (costo USD 0 en APIs). Ningún agente lee filas crudas con PII.

## Comandos (se completan conforme existan)
- Pruebas: `.\.venv\Scripts\python.exe -m pytest -v`
- Lint Python: `.\.venv\Scripts\ruff.exe check src tests`
- Generar datos sintéticos KipuShop: `.\.venv\Scripts\python.exe -m kipu_datagate.generate_kipushop --db data/kipushop.duckdb`
- Construir y probar capas dbt-duckdb: `$env:KIPUSHOP_DB_PATH = "$PWD\data\kipushop.duckdb"; .\.venv\Scripts\dbt.exe build --project-dir dbt_kipushop --profiles-dir dbt_kipushop/profiles`
- Validar catálogo y privacidad: `.\.venv\Scripts\python.exe -m kipu_datagate.catalog_validator --repo . --db data/kipushop.duckdb`
- Validar contratos ODCS v3.2.0: `.\.venv\Scripts\python.exe -m kipu_datagate.agent_contracts --contracts contratos --db data/kipushop.duckdb`
- Extraer linaje SQLGlot → OpenLineage: `.\.venv\Scripts\python.exe -m kipu_datagate.lineage --manifest dbt_kipushop/target/manifest.json --db data/kipushop.duckdb --impact kipushop_raw.pagos.monto_pagado`

## Estilo
Español, tuteo y lenguaje simple. Recomienda una opción y explica por qué; no des catálogos.
