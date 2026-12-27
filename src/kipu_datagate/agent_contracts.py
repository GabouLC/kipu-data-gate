"""Agente 2: Contratos ODCS v3.2.0, calidad de datos y detección de breaking changes.

Opera únicamente con metadatos, contratos YAML y conteos agregados en DuckDB
(nunca lee filas crudas con PII). Toda regla o cambio de versión se entrega en
estado ``propuesta`` para aprobación humana del Dueño de Dominio.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Literal

import duckdb
from open_data_contract_standard.model import OpenDataContractStandard
from pydantic import BaseModel, ConfigDict

OdcsDimension = Literal[
    "completeness",
    "uniqueness",
    "conformity",
    "consistency",
]


class QualityRuleProposal(BaseModel):
    """Regla ODCS propuesta tras ejecutar una prueba en seco (solo conteos agregados)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    table_name: str
    rule_name: str
    odcs_dimension: OdcsDimension
    description: str
    sql_query: str
    dry_run_violations: int
    must_be: int = 0
    estado: Literal["propuesta"] = "propuesta"
    requiere_aprobacion_de: tuple[str, ...] = ("owner_dominio",)


class BreakingChangeReport(BaseModel):
    """Evaluación de compatibilidad entre dos versiones de un contrato ODCS."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    contract_id: str
    old_version: str
    new_version: str
    is_breaking: bool
    breaking_reasons: tuple[str, ...]
    recommended_version: str
    block_pr: bool
    estado: Literal["propuesta"] = "propuesta"
    requiere_aprobacion_de: tuple[str, ...] = ("owner_dominio",)


class ContractCheckResult(BaseModel):
    """Resultado de lint y test de un contrato ODCS v3.2.0."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    contract_file: str
    lint_ok: bool
    test_ok: bool | None
    details: str


def _datacontract_bin() -> str:
    scripts_dir = Path(sys.executable).parent
    for name in ("datacontract.exe", "datacontract"):
        candidate = scripts_dir / name
        if candidate.is_file():
            return str(candidate)
    return "datacontract"


def _bump_semver(version: str, major: bool) -> str:
    parts = [int(p) for p in version.split(".")[:3]]
    while len(parts) < 3:
        parts.append(0)
    if major:
        return f"{parts[0] + 1}.0.0"
    return f"{parts[0]}.{parts[1] + 1}.0"


def _major_num(version: str) -> int:
    return int(version.split(".")[0])


def propose_quality_rules_dry_run(db_path: str | Path) -> list[QualityRuleProposal]:
    """Ejecuta pruebas en seco (solo COUNT(*)) sobre kipushop_raw y propone reglas ODCS."""
    candidate_checks: list[tuple[str, str, OdcsDimension, str, str]] = [
        (
            "kipushop_raw.clientes",
            "dni_valido_8_digitos",
            "conformity",
            "El DNI debe tener exactamente 8 dígitos numéricos.",
            "SELECT count(*) FROM kipushop_raw.clientes "
            "WHERE NOT regexp_matches(coalesce(dni, ''), '^[0-9]{8}$')",
        ),
        (
            "kipushop_raw.clientes",
            "email_completo_y_valido",
            "completeness",
            "El correo electrónico no puede ser nulo ni carecer de '@'.",
            "SELECT count(*) FROM kipushop_raw.clientes "
            "WHERE email IS NULL OR NOT contains(email, '@')",
        ),
        (
            "kipushop_raw.clientes",
            "sin_duplicados_cliente_version",
            "uniqueness",
            "No deben existir duplicados exactos de (cliente_id, updated_at).",
            "SELECT count(*) FROM ("
            "  SELECT cliente_id, updated_at FROM kipushop_raw.clientes "
            "  GROUP BY 1, 2 HAVING count(*) > 1"
            ")",
        ),
        (
            "kipushop_raw.pedidos",
            "monto_total_positivo",
            "conformity",
            "Todo pedido debe tener monto_total estrictamente mayor a 0.",
            "SELECT count(*) FROM kipushop_raw.pedidos WHERE monto_total <= 0",
        ),
        (
            "kipushop_raw.pedidos",
            "sin_pedidos_huerfanos",
            "consistency",
            "Todo pedido debe referenciar un cliente_id existente en clientes.",
            "SELECT count(*) FROM kipushop_raw.pedidos p "
            "LEFT JOIN (SELECT DISTINCT cliente_id FROM kipushop_raw.clientes) c "
            "  ON p.cliente_id = c.cliente_id "
            "WHERE c.cliente_id IS NULL",
        ),
        (
            "kipushop_raw.pagos",
            "fecha_pago_no_anterior_al_pedido",
            "consistency",
            "La fecha de pago no puede ser anterior a la fecha del pedido.",
            "SELECT count(*) FROM kipushop_raw.pagos pg "
            "JOIN kipushop_raw.pedidos p ON pg.pedido_id = p.pedido_id "
            "WHERE pg.fecha_pago < p.fecha_pedido",
        ),
        (
            "kipushop_raw.envios",
            "fecha_entrega_no_anterior_a_despacho",
            "consistency",
            "La fecha de entrega real no puede ser anterior a la fecha de despacho.",
            "SELECT count(*) FROM kipushop_raw.envios "
            "WHERE fecha_entrega_real < fecha_despacho",
        ),
        (
            "kipushop_raw.envios",
            "operador_logistico_no_nulo",
            "completeness",
            "Todo envío debe registrar un operador logístico.",
            "SELECT count(*) FROM kipushop_raw.envios "
            "WHERE operador_logistico IS NULL OR trim(operador_logistico) = ''",
        ),
    ]

    con = duckdb.connect(str(db_path), read_only=True)
    proposals: list[QualityRuleProposal] = []
    try:
        for table_name, rule_name, dim, desc, query in candidate_checks:
            violations = int(con.execute(query).fetchone()[0])
            if violations > 0:
                proposals.append(
                    QualityRuleProposal(
                        table_name=table_name,
                        rule_name=rule_name,
                        odcs_dimension=dim,
                        description=desc,
                        sql_query=query,
                        dry_run_violations=violations,
                    )
                )
    finally:
        con.close()

    return proposals


def evaluate_breaking_changes(
    old_contract_path: str | Path,
    new_contract_path: str | Path,
) -> BreakingChangeReport:
    """Ejecuta `datacontract breaking` y determina si la CI debe bloquear el PR."""
    old_path = Path(old_contract_path)
    new_path = Path(new_contract_path)

    old_odcs = OpenDataContractStandard.from_string(old_path.read_text(encoding="utf-8"))
    new_odcs = OpenDataContractStandard.from_string(new_path.read_text(encoding="utf-8"))

    proc = subprocess.run(
        [
            _datacontract_bin(),
            "breaking",
            str(old_path),
            str(new_path),
            "--output-format",
            "json",
        ],
        capture_output=True,
        text=True,
        check=False,
    )

    reasons: list[str] = []
    try:
        payload = json.loads(proc.stdout)
        results = payload.get("results", []) if isinstance(payload, dict) else []
        for item in results:
            if isinstance(item, dict) and item.get("severity") == "breaking":
                reasons.append(str(item.get("reason") or item.get("description") or item))
    except json.JSONDecodeError:
        if proc.returncode != 0:
            reasons.append((proc.stdout or proc.stderr).strip())

    is_breaking = proc.returncode != 0 or len(reasons) > 0
    old_ver = old_odcs.version or "1.0.0"
    new_ver = new_odcs.version or "1.0.0"
    recommended = _bump_semver(old_ver, major=is_breaking)

    # Si hay breaking change y NO se incrementó el MAJOR, la compuerta CI bloquea el PR
    block_pr = is_breaking and (_major_num(new_ver) <= _major_num(old_ver))

    return BreakingChangeReport(
        contract_id=new_odcs.id or old_odcs.id or new_path.stem,
        old_version=old_ver,
        new_version=new_ver,
        is_breaking=is_breaking,
        breaking_reasons=tuple(reasons),
        recommended_version=recommended,
        block_pr=block_pr,
    )


def check_contracts(
    contracts_dir: str | Path,
    db_path: str | Path | None = None,
) -> list[ContractCheckResult]:
    """Corre `datacontract lint` (y `datacontract test` si se provee DuckDB) en todos los ODCS."""
    cdir = Path(contracts_dir)
    files = sorted(cdir.glob("*.odcs.yaml"))
    if not files:
        raise FileNotFoundError(f"No se encontraron contratos *.odcs.yaml en {cdir}")

    cli = _datacontract_bin()
    results: list[ContractCheckResult] = []

    for contract_file in files:
        lint_proc = subprocess.run(
            [cli, "lint", str(contract_file)],
            capture_output=True,
            text=True,
            check=False,
        )
        lint_ok = lint_proc.returncode == 0
        details = (lint_proc.stdout + "\n" + lint_proc.stderr).strip()

        test_ok: bool | None = None
        if lint_ok and db_path is not None:
            env = os.environ.copy()
            env["DATACONTRACT_DUCKDB_DATABASE"] = str(Path(db_path).resolve())
            test_proc = subprocess.run(
                [cli, "test", str(contract_file), "--server", "local_duckdb"],
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            test_ok = test_proc.returncode == 0
            details = (test_proc.stdout + "\n" + test_proc.stderr).strip()

        results.append(
            ContractCheckResult(
                contract_file=contract_file.name,
                lint_ok=lint_ok,
                test_ok=test_ok,
                details=details,
            )
        )

    return results


def main() -> None:
    parser = argparse.ArgumentParser(description="Valida contratos ODCS v3.2.0 de Kipu DataGate.")
    parser.add_argument("--contracts", default="contratos", help="Carpeta de contratos ODCS.")
    parser.add_argument("--db", default=None, help="Ruta opcional a DuckDB para correr tests.")
    args = parser.parse_args()

    results = check_contracts(args.contracts, db_path=args.db)
    failed = False
    for r in results:
        status = "OK" if (r.lint_ok and (r.test_ok in (None, True))) else "FALLA"
        print(f"[{status}] {r.contract_file} (lint={r.lint_ok}, test={r.test_ok})")
        if status == "FALLA":
            print(r.details)
            failed = True

    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
