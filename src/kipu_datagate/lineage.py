"""Extractor de linaje columna a columna (SQLGlot) -> eventos OpenLineage v2 + impacto."""

from __future__ import annotations

import argparse
import json
import uuid
from collections import deque
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import duckdb
import sqlglot
import yaml
from openlineage.client.event_v2 import InputDataset, Job, OutputDataset, Run, RunEvent, RunState
from openlineage.client.facet_v2 import column_lineage_dataset as cl
from openlineage.client.serde import Serde
from sqlglot import exp
from sqlglot.lineage import lineage as sqlglot_lineage

PRODUCER_URI = "https://github.com/GabouLC/kipu-data-gate"
DATASET_NAMESPACE = "duckdb://kipushop"
JOB_NAMESPACE = "kipu-data-gate"


@dataclass(frozen=True)
class ModelLineage:
    """Linaje de un modelo dbt a nivel de tabla y columna."""

    target_table: str
    input_tables: tuple[str, ...]
    column_lineage: dict[str, tuple[tuple[str, str], ...]]


@dataclass(frozen=True)
class ImpactReport:
    """Resultado de análisis de impacto aguas abajo para una columna origen."""

    source_table: str
    source_column: str
    impacted_columns: tuple[tuple[str, str], ...]
    impacted_glossary_terms: tuple[str, ...]


def _load_duckdb_schema(db_path: str | Path) -> dict[str, dict[str, dict[str, str]]]:
    """Lee information_schema de DuckDB para que SQLGlot resuelva SELECT * con exactitud."""
    con = duckdb.connect(str(db_path), read_only=True)
    try:
        rows = con.execute(
            """
            SELECT table_catalog, table_schema, table_name, column_name, data_type
            FROM information_schema.columns
            WHERE table_schema LIKE 'kipushop_%'
            ORDER BY table_schema, table_name, ordinal_position
            """
        ).fetchall()
    finally:
        con.close()

    schema: dict[str, dict[str, dict[str, dict[str, str]]]] = {}
    for catalog, sch, tbl, col, dtype in rows:
        schema.setdefault(catalog, {}).setdefault(sch, {}).setdefault(tbl, {})[col] = dtype
    return schema


def _normalize_table_ref(table_expr: exp.Table) -> str:
    schema = (table_expr.db or "").strip('"').lower()
    name = (table_expr.name or "").strip('"').lower()
    return f"{schema}.{name}" if schema else name


def _extract_model_column_lineage(
    target_table: str,
    compiled_sql: str,
    db_schema: dict,
    target_columns: list[str],
) -> ModelLineage:
    parsed = sqlglot.parse_one(compiled_sql, read="duckdb")
    input_tables_set: set[str] = set()
    cte_names = {cte.alias_or_name.lower() for cte in parsed.find_all(exp.CTE)}

    for tbl in parsed.find_all(exp.Table):
        ref = _normalize_table_ref(tbl)
        if ref and ref not in cte_names:
            input_tables_set.add(ref)

    col_map: dict[str, tuple[tuple[str, str], ...]] = {}
    for col in target_columns:
        try:
            root_node = sqlglot_lineage(col, parsed, schema=db_schema, dialect="duckdb")
        except Exception:
            col_map[col] = ()
            continue

        sources: set[tuple[str, str]] = set()
        for leaf in root_node.walk():
            if not leaf.downstream and isinstance(leaf.expression, exp.Table):
                src_tbl = _normalize_table_ref(leaf.expression)
                # leaf.name suele venir como 'alias.columna' o 'tabla.columna'
                src_col = leaf.name.split(".")[-1].strip('"').lower()
                if src_tbl and src_col:
                    sources.add((src_tbl, src_col))
        col_map[col] = tuple(sorted(sources))

    return ModelLineage(
        target_table=target_table,
        input_tables=tuple(sorted(input_tables_set)),
        column_lineage=col_map,
    )


def extract_dbt_lineage(
    manifest_path: str | Path,
    db_path: str | Path,
) -> list[ModelLineage]:
    """Extrae el linaje de columnas de todos los modelos dbt compilados en manifest.json."""
    manifest = json.loads(Path(manifest_path).read_text(encoding="utf-8"))
    db_schema = _load_duckdb_schema(db_path)

    con = duckdb.connect(str(db_path), read_only=True)
    try:
        cols_by_table: dict[str, list[str]] = {}
        for sch, tbl, col in con.execute(
            """
            SELECT table_schema, table_name, column_name
            FROM information_schema.columns
            WHERE table_schema LIKE 'kipushop_%'
            ORDER BY table_schema, table_name, ordinal_position
            """
        ).fetchall():
            cols_by_table.setdefault(f"{sch.lower()}.{tbl.lower()}", []).append(col.lower())
    finally:
        con.close()

    results: list[ModelLineage] = []
    for node in manifest.get("nodes", {}).values():
        if node.get("resource_type") != "model":
            continue
        compiled_sql = node.get("compiled_code") or node.get("compiled_sql")
        if not compiled_sql:
            continue
        schema_name = str(node.get("schema", "")).lower()
        alias_name = str(node.get("alias") or node.get("name", "")).lower()
        target_table = f"{schema_name}.{alias_name}"
        target_cols = cols_by_table.get(target_table, [])
        if not target_cols:
            continue
        results.append(
            _extract_model_column_lineage(target_table, compiled_sql, db_schema, target_cols)
        )

    return sorted(results, key=lambda item: item.target_table)


def build_openlineage_events(models: list[ModelLineage]) -> list[dict]:
    """Convierte el linaje de modelos en eventos OpenLineage v2 serializados a dict JSON."""
    now_iso = datetime.now(UTC).isoformat().replace("+00:00", "Z")
    serialized_events: list[dict] = []

    for model in models:
        fields_map: dict[str, cl.Fields] = {}
        for out_col, srcs in model.column_lineage.items():
            if not srcs:
                continue
            fields_map[out_col] = cl.Fields(
                inputFields=[
                    cl.InputField(namespace=DATASET_NAMESPACE, name=src_tbl, field=src_col)
                    for src_tbl, src_col in srcs
                ]
            )

        out_facets = {}
        if fields_map:
            out_facets["columnLineage"] = cl.ColumnLineageDatasetFacet(fields=fields_map)

        event = RunEvent(
            eventType=RunState.COMPLETE,
            eventTime=now_iso,
            run=Run(runId=str(uuid.uuid4())),
            job=Job(namespace=JOB_NAMESPACE, name=f"dbt.{model.target_table}"),
            producer=PRODUCER_URI,
            inputs=[
                InputDataset(namespace=DATASET_NAMESPACE, name=inp) for inp in model.input_tables
            ],
            outputs=[
                OutputDataset(
                    namespace=DATASET_NAMESPACE,
                    name=model.target_table,
                    facets=out_facets,
                )
            ],
        )
        serialized_events.append(json.loads(Serde.to_json(event)))

    return serialized_events


def _load_column_to_glossary_map(repo_root: str | Path | None) -> dict[tuple[str, str], str]:
    if repo_root is None:
        return {}
    catalog_dir = Path(repo_root) / "catalogo"
    if not catalog_dir.is_dir():
        return {}

    mapping: dict[tuple[str, str], str] = {}
    for yml_path in sorted(catalog_dir.glob("*/*.yml")):
        data = yaml.safe_load(yml_path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            continue
        table = str(data.get("tabla", "")).lower()
        for col in data.get("columnas", []):
            term = col.get("termino_glosario")
            if term:
                mapping[(table, str(col["nombre"]).lower())] = str(term)
    return mapping


def analyze_column_impact(
    models: list[ModelLineage],
    source_table: str,
    source_column: str,
    repo_root: str | Path | None = None,
) -> ImpactReport:
    """Traza recursivamente qué columnas y términos del glosario se impactan aguas abajo."""
    # Grafo dirigido: (src_table, src_col) -> set[(dst_table, dst_col)]
    downstream: dict[tuple[str, str], set[tuple[str, str]]] = {}
    for model in models:
        for dst_col, sources in model.column_lineage.items():
            dst_node = (model.target_table.lower(), dst_col.lower())
            for src_tbl, src_col in sources:
                downstream.setdefault((src_tbl.lower(), src_col.lower()), set()).add(dst_node)

    start = (source_table.lower(), source_column.lower())
    visited: set[tuple[str, str]] = set()
    queue: deque[tuple[str, str]] = deque([start])

    while queue:
        current = queue.popleft()
        for nxt in downstream.get(current, ()):
            if nxt not in visited:
                visited.add(nxt)
                queue.append(nxt)

    glossary_map = _load_column_to_glossary_map(repo_root)
    impacted_terms = sorted(
        {glossary_map[node] for node in visited if node in glossary_map}
    )

    return ImpactReport(
        source_table=start[0],
        source_column=start[1],
        impacted_columns=tuple(sorted(visited)),
        impacted_glossary_terms=tuple(impacted_terms),
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Extrae linaje SQLGlot -> OpenLineage v2.")
    parser.add_argument("--manifest", default="dbt_kipushop/target/manifest.json")
    parser.add_argument("--db", default="data/kipushop.duckdb")
    parser.add_argument("--repo", default=".")
    parser.add_argument("--out-openlineage", default=None)
    parser.add_argument(
        "--impact",
        default=None,
        help="Columna origen esquema.tabla.columna (ej. kipushop_raw.pagos.monto_pagado)",
    )
    args = parser.parse_args()

    models = extract_dbt_lineage(args.manifest, args.db)
    events = build_openlineage_events(models)
    print(f"[OK] Linaje extraído: {len(models)} modelos, {len(events)} eventos OpenLineage v2.")

    if args.out_openlineage:
        out_path = Path(args.out_openlineage)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(events, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"[OK] Eventos OpenLineage escritos en {out_path}")

    if args.impact:
        parts = args.impact.split(".")
        if len(parts) != 3:
            raise SystemExit("Formato esperado para --impact: esquema.tabla.columna")
        report = analyze_column_impact(models, f"{parts[0]}.{parts[1]}", parts[2], args.repo)
        print(f"Impacto de {report.source_table}.{report.source_column}:")
        for tbl, col in report.impacted_columns:
            print(f"  - {tbl}.{col}")
        if report.impacted_glossary_terms:
            print(f"Métricas de glosario impactadas: {', '.join(report.impacted_glossary_terms)}")


if __name__ == "__main__":
    main()
