"""Pruebas del hito H1: generador sintético KipuShop + capas DuckDB/dbt (SCD2 y grano)."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import duckdb

from kipu_datagate.generate_kipushop import generate_kipushop_db

REPO_ROOT = Path(__file__).resolve().parents[1]
DBT_DIR = REPO_ROOT / "dbt_kipushop"


def _dbt_executable() -> str:
    """Resuelve el ejecutable de dbt dentro del entorno Python activo."""
    scripts_dir = Path(sys.executable).parent
    for candidate in ("dbt.exe", "dbt"):
        path = scripts_dir / candidate
        if path.is_file():
            return str(path)
    return "dbt"


def test_h1_raw_generation_and_injected_errors(tmp_path: Path) -> None:
    db_path = tmp_path / "kipushop_raw_test.duckdb"
    summary = generate_kipushop_db(db_path, seed=42)

    assert summary.clientes_rows == 218
    assert summary.pedidos_rows == 506
    assert summary.pagos_rows == 576
    assert summary.envios_rows == 460

    con = duckdb.connect(str(db_path), read_only=True)
    try:
        # Verificar existencia exacta de los errores inyectados en kipushop_raw
        bad_dni = con.execute(
            "SELECT count(*) FROM kipushop_raw.clientes "
            "WHERE NOT regexp_matches(coalesce(dni, ''), '^[0-9]{8}$')"
        ).fetchone()[0]
        bad_email = con.execute(
            "SELECT count(*) FROM kipushop_raw.clientes "
            "WHERE email IS NULL OR NOT contains(email, '@')"
        ).fetchone()[0]
        dup_clientes = con.execute(
            "SELECT count(*) FROM ("
            "  SELECT cliente_id, updated_at FROM kipushop_raw.clientes "
            "  GROUP BY 1, 2 HAVING count(*) > 1"
            ")"
        ).fetchone()[0]
        bad_monto_pedidos = con.execute(
            "SELECT count(*) FROM kipushop_raw.pedidos WHERE monto_total <= 0"
        ).fetchone()[0]
        orphan_pedidos = con.execute(
            "SELECT count(*) FROM kipushop_raw.pedidos p "
            "LEFT JOIN (SELECT DISTINCT cliente_id FROM kipushop_raw.clientes) c "
            "  ON p.cliente_id = c.cliente_id "
            "WHERE c.cliente_id IS NULL"
        ).fetchone()[0]
        bad_pagos_monto = con.execute(
            "SELECT count(*) FROM kipushop_raw.pagos WHERE monto_pagado < 0"
        ).fetchone()[0]
        bad_pagos_fecha = con.execute(
            "SELECT count(*) FROM kipushop_raw.pagos pg "
            "JOIN kipushop_raw.pedidos p ON pg.pedido_id = p.pedido_id "
            "WHERE pg.fecha_pago < p.fecha_pedido"
        ).fetchone()[0]
        bad_envios_fecha = con.execute(
            "SELECT count(*) FROM kipushop_raw.envios "
            "WHERE fecha_entrega_real < fecha_despacho"
        ).fetchone()[0]
        null_operador = con.execute(
            "SELECT count(*) FROM kipushop_raw.envios WHERE operador_logistico IS NULL"
        ).fetchone()[0]
    finally:
        con.close()

    assert bad_dni >= 5
    assert bad_email >= 4
    assert dup_clientes == 3
    assert bad_monto_pedidos == 4
    assert orphan_pedidos == 3
    assert bad_pagos_monto == 4
    assert bad_pagos_fecha >= 3
    assert bad_envios_fecha == 4
    assert null_operador == 3


def test_h1_dbt_build_scd2_and_no_fanout(tmp_path: Path) -> None:
    db_path = tmp_path / "kipushop_dbt_test.duckdb"
    generate_kipushop_db(db_path, seed=42)

    env = os.environ.copy()
    env["KIPUSHOP_DB_PATH"] = str(db_path)

    result = subprocess.run(
        [
            _dbt_executable(),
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
    assert result.returncode == 0, f"dbt build falló:\n{result.stdout}\n{result.stderr}"

    con = duckdb.connect(str(db_path), read_only=True)
    try:
        # 1) SCD2: existen 15 clientes con historial de 2 versiones y exactamente 1 actual
        scd2_clients = con.execute(
            "SELECT count(*) FROM ("
            "  SELECT cliente_id FROM kipushop_marts.dim_clientes_scd2 "
            "  GROUP BY cliente_id HAVING count(*) = 2"
            ")"
        ).fetchone()[0]
        multi_current = con.execute(
            "SELECT count(*) FROM ("
            "  SELECT cliente_id FROM kipushop_marts.dim_clientes_scd2 "
            "  WHERE es_actual GROUP BY cliente_id HAVING count(*) > 1"
            ")"
        ).fetchone()[0]

        # 2) Anti-fan-out: pedidos con 2 intentos de pago aparecen 1 sola vez en fct_pedidos
        multi_pay_orders_in_mart = con.execute(
            "SELECT count(*) FROM kipushop_marts.fct_pedidos WHERE intentos_pago >= 2"
        ).fetchone()[0]
        dup_pedidos_in_mart = con.execute(
            "SELECT count(*) FROM ("
            "  SELECT pedido_id FROM kipushop_marts.fct_pedidos "
            "  GROUP BY pedido_id HAVING count(*) > 1"
            ")"
        ).fetchone()[0]
        non_positive_pedidos = con.execute(
            "SELECT count(*) FROM kipushop_marts.fct_pedidos WHERE monto_total <= 0"
        ).fetchone()[0]

        # 3) Conteos positivos en los 4 marts
        mart_counts = {
            t: con.execute(f"SELECT count(*) FROM kipushop_marts.{t}").fetchone()[0]
            for t in ("dim_clientes_scd2", "fct_pedidos", "fct_pagos", "fct_envios")
        }
    finally:
        con.close()

    assert scd2_clients == 15
    assert multi_current == 0
    assert multi_pay_orders_in_mart >= 70
    assert dup_pedidos_in_mart == 0
    assert non_positive_pedidos == 0
    assert all(count > 0 for count in mart_counts.values())
