# Kipu DataGate (`kipu-data-gate`)

[![Kipu DataGate CI](https://github.com/GabouLC/kipu-data-gate/actions/workflows/ci.yml/badge.svg)](https://github.com/GabouLC/kipu-data-gate/actions/workflows/ci.yml)
[![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![ODCS v3.2.0](https://img.shields.io/badge/ODCS-v3.2.0-0F766E)](https://bitol-io.github.io/open-data-contract-standard/)
[![License: MIT](https://img.shields.io/badge/License-MIT-1E293B)](LICENSE)

**Gobierno de datos como código: los agentes de IA proponen en cada PR, las personas aprueban.**

Construido sobre un e-commerce peruano ficticio — ***KipuShop*** (*kipu*: sistema andino de registro y control de datos) — con datos **100 % sintéticos** y arquitectura híbrida de **costo USD 0** (local en DuckDB + CI en GitHub Actions + despliegue real en Google Cloud BigQuery Free Tier).

> Estado: **H4 completado** (linaje columna a columna `SQLGlot` → eventos **OpenLineage v2**, plano de control con pasaportes JSON, auditoría `auditoria/log.jsonl` alineada al D.S. N.° 115-2025-PCM y **Agente 3** generando expediente de impacto para PR). Proyecto personal de aprendizaje y portafolio público.

## Qué resuelve

En la mayoría de organizaciones el gobierno de datos vive en documentos estáticos, hojas de cálculo y actas. **Kipu DataGate** lo convierte en **compuertas automáticas en Git**:

- **Reglas como código** que bloquean un Pull Request si falta dueño, glosario, etiqueta de sensibilidad o si un cambio rompe un contrato de datos (**ODCS v3.2.0**).
- **3 agentes *human-in-the-loop* sin acceso a PII** que proponen documentación, clasificación de privacidad, reglas de calidad y análisis de impacto columna a columna a partir de metadatos y perfiles agregados.
- **Supervisión humana auditable:** cada decisión queda registrada en `docs/decisiones/DEC-*.md`, pasaportes por dataset y `auditoria/log.jsonl`.

## Arquitectura en 4 capas

1. **Registro (Git como fuente de verdad):** datasets, columnas, dueños, dominios (`clientes`, `pedidos`, `pagos`, `envios`) y glosario en YAML (`catalogo/`, `glosario.yml`).
2. **Reglas y contratos:** validador Python en CI, contratos **ODCS v3.2.0** (`datacontract-cli`), pruebas de `dbt`, linaje por columna (`sqlglot` → **OpenLineage**) y enmascaramiento (**DuckDB** en local + **BigQuery Policy Tags / Dynamic Data Masking** en GCP).
3. **Plano de control:** pasaportes por dataset (`pasaportes/*.json`), registro de decisiones (`docs/decisiones/DEC-*.md`) y bitácora de auditoría (`auditoria/log.jsonl`).
4. **3 Agentes HITL (cero PII):** Documentador/Clasificador, Contratos/Calidad y Linaje/Expediente de PR. Proponen cambios; nunca los aplican ni certifican sin aprobación humana.

Detalle técnico en [docs/ARQUITECTURA.md](docs/ARQUITECTURA.md). Roadmap por hitos en [docs/PLAN_APRENDIZAJE_Y_CONSTRUCCION.md](docs/PLAN_APRENDIZAJE_Y_CONSTRUCCION.md).

## Estándares y normativa de referencia

- **DAMA-DMBOK2** (marco de gobierno y gestión de datos)
- **Open Data Contract Standard (ODCS v3.2.0)** (Bitol / Linux Foundation AI & Data)
- **OpenLineage** (estándar abierto de linaje)
- **Ley N.° 29733** y su Reglamento **D.S. N.° 016-2024-JUS** (Protección de Datos Personales, Perú)
- **Ley N.° 31814** y su Reglamento **D.S. N.° 115-2025-PCM** (Uso de Inteligencia Artificial, Perú)

## Cómo correrlo en local (USD 0)

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe -m kipu_datagate.generate_kipushop --db data/kipushop.duckdb
.\.venv\Scripts\python.exe -m pytest -v
```

## Aviso

Todos los datos, nombres, esquemas y reglas de este repositorio son ficticios y sintéticos. No contiene información de ninguna empresa real. Las implementaciones normativas reflejan buenas prácticas técnicas de privacidad desde el diseño y no sustituyen asesoría legal formal.
