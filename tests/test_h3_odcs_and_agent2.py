"""Pruebas del hito H3: contratos ODCS v3.2.0, datacontract-cli y Agente 2."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from open_data_contract_standard.model import OpenDataContractStandard

from kipu_datagate.agent_contracts import (
    check_contracts,
    evaluate_breaking_changes,
    propose_quality_rules_dry_run,
)
from kipu_datagate.generate_kipushop import generate_kipushop_db

REPO_ROOT = Path(__file__).resolve().parents[1]
DBT_DIR = REPO_ROOT / "dbt_kipushop"
CONTRACTS_DIR = REPO_ROOT / "contratos"


def _build_marts_db(tmp_path: Path) -> Path:
    db_path = tmp_path / "kipushop_h3.duckdb"
    generate_kipushop_db(db_path, seed=42)

    scripts_dir = Path(sys.executable).parent
    dbt_bin = str(scripts_dir / "dbt.exe") if (scripts_dir / "dbt.exe").is_file() else "dbt"
    env = os.environ.copy()
    env["KIPUSHOP_DB_PATH"] = str(db_path)

    res = subprocess.run(
        [
            dbt_bin,
            "build",
            "--project-dir",
            str(DBT_DIR),
            "--profiles-dir",
            str(DBT_DIR / "profiles"),
            "--target-path",
            str(tmp_path / "dbt_target"),
        ],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert res.returncode == 0, f"dbt build falló:\n{res.stdout}\n{res.stderr}"
    return db_path


def test_h3_contracts_follow_odcs_32_with_ai_context() -> None:
    files = sorted(CONTRACTS_DIR.glob("*.odcs.yaml"))
    assert len(files) == 4

    for path in files:
        odcs = OpenDataContractStandard.from_string(path.read_text(encoding="utf-8"))
        assert odcs.apiVersion == "v3.2.0"
        assert odcs.kind == "DataContract"
        assert odcs.context is not None
        assert odcs.context.instructions, f"{path.name} debe incluir context.instructions para IA"
        assert odcs.context.constraints, f"{path.name} debe incluir context.constraints para IA"


def test_h3_all_odcs_contracts_lint_and_pass_on_duckdb_marts(tmp_path: Path) -> None:
    db_path = _build_marts_db(tmp_path)
    results = check_contracts(CONTRACTS_DIR, db_path=db_path)

    assert len(results) == 4
    for r in results:
        assert r.lint_ok, f"Lint falló en {r.contract_file}:\n{r.details}"
        assert r.test_ok is True, f"Test ODCS falló en {r.contract_file}:\n{r.details}"


def test_h3_agent2_detects_h1_injected_errors_in_raw_dry_run(tmp_path: Path) -> None:
    db_path = tmp_path / "kipushop_raw_h3.duckdb"
    generate_kipushop_db(db_path, seed=42)

    proposals = propose_quality_rules_dry_run(db_path)
    by_rule = {p.rule_name: p for p in proposals}

    # Confirma que el Agente 2 encontró los errores inyectados en los 4 dominios de H1
    expected_rules = {
        "dni_valido_8_digitos",
        "email_completo_y_valido",
        "sin_duplicados_cliente_version",
        "monto_total_positivo",
        "sin_pedidos_huerfanos",
        "fecha_pago_no_anterior_al_pedido",
        "fecha_entrega_no_anterior_a_despacho",
        "operador_logistico_no_nulo",
    }
    assert expected_rules.issubset(by_rule.keys())
    assert all(p.estado == "propuesta" for p in proposals)
    assert all(p.dry_run_violations > 0 for p in proposals)


def test_h3_breaking_change_blocks_pr_and_requires_major_bump(tmp_path: Path) -> None:
    original = CONTRACTS_DIR / "pedidos_fct_pedidos.odcs.yaml"
    broken = tmp_path / "pedidos_fct_pedidos_renombrado.odcs.yaml"

    # Simulamos el cambio incompatible de la pregunta 2: monto_aprobado -> importe_aprobado
    # manteniendo versión 1.0.0 (o 1.1.0) sin subir a 2.0.0
    broken.write_text(
        original.read_text(encoding="utf-8")
        .replace("version: 1.0.0", "version: 1.1.0", 1)
        .replace("name: monto_aprobado", "name: importe_aprobado", 1),
        encoding="utf-8",
    )

    report = evaluate_breaking_changes(original, broken)
    assert report.is_breaking is True
    assert report.recommended_version == "2.0.0"
    assert report.block_pr is True
    assert report.estado == "propuesta"
