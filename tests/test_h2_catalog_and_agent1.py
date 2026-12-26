"""Pruebas y evaluaciones (evals) del hito H2: registro, privacidad y Agente 1 sin PII."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import duckdb
import pytest
from pydantic import ValidationError

from kipu_datagate.agent_classifier import classify_column, classify_table_profiles
from kipu_datagate.catalog_validator import validate_registry
from kipu_datagate.generate_kipushop import generate_kipushop_db
from kipu_datagate.profiler import ColumnProfile, profile_table

REPO_ROOT = Path(__file__).resolve().parents[1]
DBT_DIR = REPO_ROOT / "dbt_kipushop"


def _build_temp_kipushop(tmp_path: Path) -> Path:
    db_path = tmp_path / "kipushop_h2.duckdb"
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


def test_h2_catalog_and_glossary_pass_against_duckdb(tmp_path: Path) -> None:
    db_path = _build_temp_kipushop(tmp_path)
    report = validate_registry(REPO_ROOT, db_path=db_path)

    assert report.ok, f"Errores inesperados en catálogo: {report.errors}"
    assert report.tables_checked == 4
    assert report.columns_checked == 42
    assert report.glossary_terms == 6


def test_h2_ci_gate_blocks_unclassified_new_column(tmp_path: Path) -> None:
    db_path = _build_temp_kipushop(tmp_path)

    # Simulamos un cambio sin declarar en catalogo/clientes/dim_clientes_scd2.yml
    con = duckdb.connect(str(db_path))
    try:
        con.execute(
            "ALTER TABLE kipushop_marts.dim_clientes_scd2 ADD COLUMN fecha_nacimiento DATE;"
        )
    finally:
        con.close()

    report = validate_registry(REPO_ROOT, db_path=db_path)
    assert not report.ok
    assert any("fecha_nacimiento" in err for err in report.errors)


def test_h2_ci_gate_blocks_personal_column_without_masking(tmp_path: Path) -> None:
    fake_repo = tmp_path / "repo_roto"
    shutil.copytree(REPO_ROOT / "catalogo", fake_repo / "catalogo")
    shutil.copy2(REPO_ROOT / "glosario.yml", fake_repo / "glosario.yml")

    broken = fake_repo / "catalogo" / "clientes" / "dim_clientes_scd2.yml"
    broken.write_text(
        broken.read_text(encoding="utf-8").replace(
            'sensibilidad: "personal"\n    enmascaramiento: "parcial"',
            'sensibilidad: "personal"\n    enmascaramiento: "ninguno"',
            1,
        ),
        encoding="utf-8",
    )

    report = validate_registry(fake_repo)
    assert not report.ok
    assert any("enmascaramiento" in err for err in report.errors)


def test_h2_masked_view_hides_raw_pii(tmp_path: Path) -> None:
    db_path = _build_temp_kipushop(tmp_path)
    con = duckdb.connect(str(db_path), read_only=True)
    try:
        exposed_dnis = con.execute(
            "SELECT count(*) FROM kipushop_marts.vw_clientes_enmascarados "
            "WHERE regexp_matches(dni_enmascarado, '^[0-9]{8}$')"
        ).fetchone()[0]
        unmasked_emails = con.execute(
            "SELECT count(*) FROM kipushop_marts.vw_clientes_enmascarados "
            "WHERE NOT starts_with(email_enmascarado, '***@')"
        ).fetchone()[0]
        unredacted_dirs = con.execute(
            "SELECT count(*) FROM kipushop_marts.vw_clientes_enmascarados "
            "WHERE direccion_redactada <> '[REDACTADO]'"
        ).fetchone()[0]
        total_rows = con.execute(
            "SELECT count(*) FROM kipushop_marts.vw_clientes_enmascarados"
        ).fetchone()[0]
    finally:
        con.close()

    assert total_rows == 206
    assert exposed_dnis == 0
    assert unmasked_emails == 0
    assert unredacted_dirs == 0


def test_h2_guardrail_profiler_never_exposes_pii_values(tmp_path: Path) -> None:
    # 1) El contrato Pydantic del perfil rechaza cualquier intento de pasar filas o muestras
    with pytest.raises(ValidationError):
        ColumnProfile(
            table_name="kipushop_marts.dim_clientes_scd2",
            column_name="dni",
            data_type="VARCHAR",
            total_rows=10,
            null_pct=0.0,
            distinct_ratio=1.0,
            avg_length=8.0,
            match_dni_pct=1.0,
            match_email_pct=0.0,
            match_phone_pe_pct=0.0,
            sample_values=["12345678"],  # type: ignore[call-arg]
        )

    # 2) Ningún valor real (DNI, email, nombre) aparece en el JSON que recibe el Agente 1
    db_path = _build_temp_kipushop(tmp_path)
    profiles = profile_table(db_path, "kipushop_marts", "dim_clientes_scd2")
    serialized = "\n".join(p.model_dump_json() for p in profiles)

    con = duckdb.connect(str(db_path), read_only=True)
    try:
        samples = con.execute(
            "SELECT dni, email, nombre_completo FROM kipushop_marts.dim_clientes_scd2 LIMIT 20"
        ).fetchall()
    finally:
        con.close()

    for dni, email, nombre in samples:
        assert dni not in serialized
        assert email not in serialized
        assert nombre not in serialized

    # 3) El Agente 1 clasifica correctamente las columnas reales de dim_clientes_scd2
    proposals = {p.column_name: p for p in classify_table_profiles(profiles)}
    assert proposals["dni"].sensibilidad == "personal"
    assert proposals["email"].sensibilidad == "personal"
    assert proposals["telefono"].sensibilidad == "personal"
    assert proposals["nombre_completo"].sensibilidad == "personal"
    assert proposals["direccion"].sensibilidad == "personal"
    assert proposals["ciudad"].sensibilidad == "publico"
    assert all(p.estado == "propuesta" for p in proposals.values())


def test_h2_agent1_golden_eval_100_percent() -> None:
    """Eval determinista (LLMOps/AgentOps) sobre 12 columnas etiquetadas a mano."""
    golden_cases: list[tuple[ColumnProfile, str]] = [
        # Nombre opaco pero 97 % patrón DNI -> personal (Ley 29733)
        (
            ColumnProfile(
                table_name="kipushop_marts.dim_clientes_scd2",
                column_name="doc_ref",
                data_type="VARCHAR",
                total_rows=200,
                null_pct=0.0,
                distinct_ratio=0.98,
                avg_length=8.0,
                match_dni_pct=0.97,
                match_email_pct=0.0,
                match_phone_pe_pct=0.0,
            ),
            "personal",
        ),
        (
            ColumnProfile(
                table_name="kipushop_marts.dim_clientes_scd2",
                column_name="contacto_x",
                data_type="VARCHAR",
                total_rows=200,
                null_pct=0.01,
                distinct_ratio=0.99,
                avg_length=24.0,
                match_dni_pct=0.0,
                match_email_pct=0.98,
                match_phone_pe_pct=0.0,
            ),
            "personal",
        ),
        (
            ColumnProfile(
                table_name="kipushop_marts.dim_clientes_scd2",
                column_name="fono_alt",
                data_type="VARCHAR",
                total_rows=200,
                null_pct=0.0,
                distinct_ratio=0.95,
                avg_length=9.0,
                match_dni_pct=0.0,
                match_email_pct=0.0,
                match_phone_pe_pct=0.95,
            ),
            "personal",
        ),
        (
            ColumnProfile(
                table_name="kipushop_marts.dim_clientes_scd2",
                column_name="fecha_nacimiento",
                data_type="DATE",
                total_rows=200,
                null_pct=0.0,
                distinct_ratio=0.9,
                avg_length=10.0,
                match_dni_pct=0.0,
                match_email_pct=0.0,
                match_phone_pe_pct=0.0,
            ),
            "personal",
        ),
        (
            ColumnProfile(
                table_name="kipushop_marts.dim_clientes_scd2",
                column_name="direccion_envio",
                data_type="VARCHAR",
                total_rows=200,
                null_pct=0.0,
                distinct_ratio=0.95,
                avg_length=28.0,
                match_dni_pct=0.0,
                match_email_pct=0.0,
                match_phone_pe_pct=0.0,
            ),
            "personal",
        ),
        # Art. 2.5 Ley 29733: ingresos económicos y salud -> sensible
        (
            ColumnProfile(
                table_name="kipushop_marts.dim_clientes_scd2",
                column_name="ingreso_mensual_pen",
                data_type="DOUBLE",
                total_rows=200,
                null_pct=0.05,
                distinct_ratio=0.7,
                avg_length=7.0,
                match_dni_pct=0.0,
                match_email_pct=0.0,
                match_phone_pe_pct=0.0,
            ),
            "sensible",
        ),
        (
            ColumnProfile(
                table_name="kipushop_marts.dim_clientes_scd2",
                column_name="diagnostico_salud",
                data_type="VARCHAR",
                total_rows=200,
                null_pct=0.8,
                distinct_ratio=0.1,
                avg_length=15.0,
                match_dni_pct=0.0,
                match_email_pct=0.0,
                match_phone_pe_pct=0.0,
            ),
            "sensible",
        ),
        # Públicos
        (
            ColumnProfile(
                table_name="kipushop_marts.fct_pedidos",
                column_name="ciudad_cliente_en_pedido",
                data_type="VARCHAR",
                total_rows=477,
                null_pct=0.0,
                distinct_ratio=0.02,
                avg_length=6.0,
                match_dni_pct=0.0,
                match_email_pct=0.0,
                match_phone_pe_pct=0.0,
            ),
            "publico",
        ),
        (
            ColumnProfile(
                table_name="kipushop_marts.fct_pedidos",
                column_name="moneda",
                data_type="VARCHAR",
                total_rows=477,
                null_pct=0.0,
                distinct_ratio=0.01,
                avg_length=3.0,
                match_dni_pct=0.0,
                match_email_pct=0.0,
                match_phone_pe_pct=0.0,
            ),
            "publico",
        ),
        (
            ColumnProfile(
                table_name="kipushop_marts.fct_envios",
                column_name="operador_logistico",
                data_type="VARCHAR",
                total_rows=435,
                null_pct=0.0,
                distinct_ratio=0.01,
                avg_length=6.0,
                match_dni_pct=0.0,
                match_email_pct=0.0,
                match_phone_pe_pct=0.0,
            ),
            "publico",
        ),
        # Internos
        (
            ColumnProfile(
                table_name="kipushop_marts.fct_pedidos",
                column_name="monto_total",
                data_type="DOUBLE",
                total_rows=477,
                null_pct=0.0,
                distinct_ratio=0.95,
                avg_length=6.0,
                match_dni_pct=0.0,
                match_email_pct=0.0,
                match_phone_pe_pct=0.0,
            ),
            "interno",
        ),
        (
            ColumnProfile(
                table_name="kipushop_marts.fct_pedidos",
                column_name="pedido_id",
                data_type="VARCHAR",
                total_rows=477,
                null_pct=0.0,
                distinct_ratio=1.0,
                avg_length=9.0,
                match_dni_pct=0.0,
                match_email_pct=0.0,
                match_phone_pe_pct=0.0,
            ),
            "interno",
        ),
    ]

    hits = 0
    for profile, expected in golden_cases:
        proposal = classify_column(profile)
        assert proposal.estado == "propuesta"
        if proposal.sensibilidad == expected:
            hits += 1

    accuracy = hits / len(golden_cases)
    assert accuracy == 1.0, f"Precisión del Agente 1 por debajo del umbral: {accuracy:.1%}"
