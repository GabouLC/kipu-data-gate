"""Validador del registro (catálogo YAML + glosario) y compuerta anti-PII sin clasificar."""

from __future__ import annotations

import argparse
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

import duckdb
import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from kipu_datagate import KIPUSHOP_DOMAINS, SENSITIVITY_LEVELS

MaskingPolicy = Literal["ninguno", "parcial", "hash_sha256", "redactado"]
AssetState = Literal["propuesta", "revisado", "certificado"]


class GlossaryTerm(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=2)
    nombre: str = Field(min_length=2)
    dominio_dueno: str
    definicion: str = Field(min_length=10)
    activos_relacionados: list[str] = Field(min_length=1)

    @model_validator(mode="after")
    def _validate_domain(self) -> GlossaryTerm:
        if self.dominio_dueno not in KIPUSHOP_DOMAINS:
            raise ValueError(
                f"dominio_dueno inválido '{self.dominio_dueno}'; permitidos: {KIPUSHOP_DOMAINS}"
            )
        return self


class GlossaryFile(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version: str
    proyecto: str
    normativa_referencia: list[str] = Field(min_length=1)
    terminos: list[GlossaryTerm] = Field(min_length=1)


class ColumnSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")

    nombre: str = Field(min_length=1)
    tipo: str = Field(min_length=1)
    sensibilidad: str
    enmascaramiento: MaskingPolicy
    descripcion: str = Field(min_length=5)
    termino_glosario: str | None = None

    @model_validator(mode="after")
    def _validate_privacy(self) -> ColumnSpec:
        if self.sensibilidad not in SENSITIVITY_LEVELS:
            raise ValueError(
                f"sensibilidad inválida '{self.sensibilidad}'; permitidas: {SENSITIVITY_LEVELS}"
            )
        if self.sensibilidad in {"personal", "sensible"} and self.enmascaramiento == "ninguno":
            raise ValueError(
                f"Columna '{self.nombre}' marcada como '{self.sensibilidad}' "
                "exige política de enmascaramiento distinta de 'ninguno'."
            )
        return self


class TableCatalogSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tabla: str = Field(min_length=3)
    dominio: str
    owner_negocio: str = Field(min_length=3)
    owner_tecnico: str = Field(min_length=2)
    grano: str = Field(min_length=5)
    estado: AssetState
    descripcion: str = Field(min_length=10)
    columnas: list[ColumnSpec] = Field(min_length=1)

    @model_validator(mode="after")
    def _validate_table(self) -> TableCatalogSpec:
        if self.dominio not in KIPUSHOP_DOMAINS:
            raise ValueError(f"dominio inválido '{self.dominio}'; permitidos: {KIPUSHOP_DOMAINS}")
        seen: set[str] = set()
        for col in self.columnas:
            if col.nombre in seen:
                raise ValueError(f"Columna duplicada '{col.nombre}' en {self.tabla}")
            seen.add(col.nombre)
        return self


@dataclass
class ValidationReport:
    """Resultado de la compuerta de catálogo y privacidad."""

    tables_checked: int = 0
    columns_checked: int = 0
    glossary_terms: int = 0
    errors: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return len(self.errors) == 0


def _load_yaml(path: Path) -> object:
    with path.open("r", encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def validate_registry(
    repo_root: str | Path,
    db_path: str | Path | None = None,
    marts_schema: str = "kipushop_marts",
) -> ValidationReport:
    """Valida glosario.yml, catalogo/<dominio>/*.yml y opcionalmente cruza con DuckDB."""
    root = Path(repo_root)
    report = ValidationReport()

    glossary_path = root / "glosario.yml"
    glossary_ids: set[str] = set()
    if not glossary_path.is_file():
        report.errors.append(f"Falta glosario obligatorio: {glossary_path}")
    else:
        try:
            glossary = GlossaryFile.model_validate(_load_yaml(glossary_path))
            for term in glossary.terminos:
                if term.id in glossary_ids:
                    report.errors.append(f"Término de glosario duplicado: '{term.id}'")
                glossary_ids.add(term.id)
            report.glossary_terms = len(glossary.terminos)
        except (ValidationError, yaml.YAMLError) as exc:
            report.errors.append(f"Error en glosario.yml: {exc}")

    catalog_root = root / "catalogo"
    catalog_by_table: dict[str, TableCatalogSpec] = {}
    yaml_files = sorted(catalog_root.glob("*/*.yml")) if catalog_root.is_dir() else []
    if not yaml_files:
        report.errors.append("No se encontraron archivos YAML en catalogo/<dominio>/*.yml")

    for yml_path in yaml_files:
        folder_domain = yml_path.parent.name
        try:
            spec = TableCatalogSpec.model_validate(_load_yaml(yml_path))
        except (ValidationError, yaml.YAMLError) as exc:
            report.errors.append(f"Error en {yml_path.relative_to(root)}: {exc}")
            continue

        if spec.dominio != folder_domain:
            report.errors.append(
                f"{yml_path.relative_to(root)}: dominio '{spec.dominio}' "
                f"no coincide con carpeta '{folder_domain}'"
            )

        for col in spec.columnas:
            if col.termino_glosario and col.termino_glosario not in glossary_ids:
                report.errors.append(
                    f"{spec.tabla}.{col.nombre}: termino_glosario '{col.termino_glosario}' "
                    "no existe en glosario.yml"
                )

        catalog_by_table[spec.tabla] = spec
        report.tables_checked += 1
        report.columns_checked += len(spec.columnas)

    # Cruce opcional contra DuckDB: ninguna columna física de marts puede quedar sin clasificar
    if db_path is not None:
        con = duckdb.connect(str(db_path), read_only=True)
        try:
            rows = con.execute(
                """
                SELECT table_name, column_name
                FROM information_schema.columns
                WHERE table_schema = ?
                  AND table_name NOT LIKE 'vw_%'
                ORDER BY table_name, ordinal_position
                """,
                [marts_schema],
            ).fetchall()
        finally:
            con.close()

        db_cols_by_table: dict[str, list[str]] = {}
        for tbl, col_name in rows:
            fqn = f"{marts_schema}.{tbl}"
            db_cols_by_table.setdefault(fqn, []).append(col_name)

        for fqn, actual_cols in db_cols_by_table.items():
            if fqn not in catalog_by_table:
                report.errors.append(f"Tabla física '{fqn}' no está registrada en catalogo/.")
                continue
            declared = {c.nombre for c in catalog_by_table[fqn].columnas}
            missing = [col for col in actual_cols if col not in declared]
            if missing:
                report.errors.append(
                    f"Columnas sin clasificar en '{fqn}': {', '.join(missing)}"
                )

    return report


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Valida glosario y catálogo YAML de Kipu DataGate."
    )
    parser.add_argument("--repo", default=".", help="Raíz del repositorio (default: .)")
    parser.add_argument("--db", default=None, help="Ruta opcional a DuckDB para cruce físico.")
    args = parser.parse_args()

    report = validate_registry(args.repo, db_path=args.db)
    if not report.ok:
        for err in report.errors:
            print(f"[FALLA] {err}")
        raise SystemExit(1)

    print(
        f"[OK] Registro validado: {report.tables_checked} tablas, "
        f"{report.columns_checked} columnas clasificadas, {report.glossary_terms} términos."
    )


if __name__ == "__main__":
    main()
