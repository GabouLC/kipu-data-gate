"""Perfilador estadístico libre de PII.

Extrae únicamente metadatos de esquema y proporciones agregadas de DuckDB en
modo solo lectura. Nunca lee, almacena ni devuelve filas crudas ni muestras.
"""

from __future__ import annotations

import re
from pathlib import Path

import duckdb
from pydantic import BaseModel, ConfigDict, Field

_SAFE_IDENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


class ColumnProfile(BaseModel):
    """Ficha estadística agregada de una columna (sin filas ni muestras)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    table_name: str
    column_name: str
    data_type: str
    total_rows: int = Field(ge=0)
    null_pct: float = Field(ge=0.0, le=1.0)
    distinct_ratio: float = Field(ge=0.0, le=1.0)
    avg_length: float = Field(ge=0.0)
    match_dni_pct: float = Field(ge=0.0, le=1.0)
    match_email_pct: float = Field(ge=0.0, le=1.0)
    match_phone_pe_pct: float = Field(ge=0.0, le=1.0)


def _assert_identifier(name: str) -> str:
    if not _SAFE_IDENT.match(name):
        raise ValueError(f"Identificador SQL inválido: {name!r}")
    return name


def profile_table(db_path: str | Path, schema: str, table: str) -> list[ColumnProfile]:
    """Calcula perfiles agregados sin PII para todas las columnas de una tabla DuckDB."""
    safe_schema = _assert_identifier(schema)
    safe_table = _assert_identifier(table)

    con = duckdb.connect(str(db_path), read_only=True)
    try:
        cols = con.execute(
            """
            SELECT column_name, data_type
            FROM information_schema.columns
            WHERE table_schema = ? AND table_name = ?
            ORDER BY ordinal_position
            """,
            [safe_schema, safe_table],
        ).fetchall()

        if not cols:
            raise ValueError(f"Tabla no encontrada o vacía de columnas: {safe_schema}.{safe_table}")

        profiles: list[ColumnProfile] = []
        for col_name, data_type in cols:
            safe_col = _assert_identifier(col_name)
            row = con.execute(
                f"""
                SELECT
                    count(*) AS total_rows,
                    coalesce(avg(CASE WHEN "{safe_col}" IS NULL THEN 1.0 ELSE 0.0 END), 0.0),
                    CASE
                        WHEN count(*) = 0 THEN 0.0
                        ELSE least(1.0, cast(count(DISTINCT "{safe_col}") AS DOUBLE) / count(*))
                    END,
                    coalesce(avg(length(cast("{safe_col}" AS VARCHAR))), 0.0),
                    coalesce(
                        avg(
                            CASE
                                WHEN regexp_matches(
                                    coalesce(trim(cast("{safe_col}" AS VARCHAR)), ''),
                                    '^[0-9]{{8}}$'
                                ) THEN 1.0 ELSE 0.0
                            END
                        ),
                        0.0
                    ),
                    coalesce(
                        avg(
                            CASE
                                WHEN regexp_matches(
                                    coalesce(trim(cast("{safe_col}" AS VARCHAR)), ''),
                                    '^[^@\\s]+@[^@\\s]+\\.[^@\\s]+$'
                                ) THEN 1.0 ELSE 0.0
                            END
                        ),
                        0.0
                    ),
                    coalesce(
                        avg(
                            CASE
                                WHEN regexp_matches(
                                    coalesce(trim(cast("{safe_col}" AS VARCHAR)), ''),
                                    '^9[0-9]{{8}}$'
                                ) THEN 1.0 ELSE 0.0
                            END
                        ),
                        0.0
                    )
                FROM "{safe_schema}"."{safe_table}"
                """
            ).fetchone()

            profiles.append(
                ColumnProfile(
                    table_name=f"{safe_schema}.{safe_table}",
                    column_name=col_name,
                    data_type=data_type,
                    total_rows=int(row[0]),
                    null_pct=round(float(row[1]), 4),
                    distinct_ratio=round(float(row[2]), 4),
                    avg_length=round(float(row[3]), 2),
                    match_dni_pct=round(float(row[4]), 4),
                    match_email_pct=round(float(row[5]), 4),
                    match_phone_pe_pct=round(float(row[6]), 4),
                )
            )
        return profiles
    finally:
        con.close()
