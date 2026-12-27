"""Pruebas del hito H4: linaje SQLGlot -> OpenLineage v2, pasaportes, auditoría y Agente 3."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from kipu_datagate.agent_lineage_pr import build_pr_dossier
from kipu_datagate.control_plane import (
    create_passport_proposal,
    record_human_decision,
    save_passport,
)
from kipu_datagate.generate_kipushop import generate_kipushop_db
from kipu_datagate.lineage import (
    analyze_column_impact,
    build_openlineage_events,
    extract_dbt_lineage,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
DBT_DIR = REPO_ROOT / "dbt_kipushop"


@pytest.fixture(scope="module")
def built_kipushop_h4(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, Path]:
    tmp_path = tmp_path_factory.mktemp("kipushop_h4")
    db_path = tmp_path / "kipushop_h4.duckdb"
    target_dir = tmp_path / "dbt_target"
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
            str(target_dir),
        ],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert res.returncode == 0, f"dbt build falló:\n{res.stdout}\n{res.stderr}"
    manifest = target_dir / "manifest.json"
    assert manifest.is_file()
    return db_path, manifest


def test_h4_sqlglot_column_lineage_matches_manual_traces(
    built_kipushop_h4: tuple[Path, Path],
) -> None:
    """Comprueba que el linaje automático de 3 columnas de negocio coincide con el trazo manual."""
    db_path, manifest = built_kipushop_h4
    models = extract_dbt_lineage(manifest, db_path)

    # Traza 1: raw.pagos.monto_pagado -> stg_pagos -> fct_pagos y fct_pedidos.monto_aprobado
    imp_pagos = analyze_column_impact(
        models, "kipushop_raw.pagos", "monto_pagado", repo_root=REPO_ROOT
    )
    assert ("kipushop_stg.stg_pagos", "monto_pagado") in imp_pagos.impacted_columns
    assert ("kipushop_marts.fct_pagos", "monto_pagado") in imp_pagos.impacted_columns
    assert ("kipushop_marts.fct_pedidos", "monto_aprobado") in imp_pagos.impacted_columns
    assert "venta_neta_aprobada" in imp_pagos.impacted_glossary_terms

    # Traza 2: raw.clientes.ciudad -> stg_clientes -> dim_clientes_scd2 -> fct_pedidos + vw
    imp_ciudad = analyze_column_impact(
        models, "kipushop_raw.clientes", "ciudad", repo_root=REPO_ROOT
    )
    assert ("kipushop_marts.dim_clientes_scd2", "ciudad") in imp_ciudad.impacted_columns
    assert (
        "kipushop_marts.fct_pedidos",
        "ciudad_cliente_en_pedido",
    ) in imp_ciudad.impacted_columns
    assert ("kipushop_marts.vw_clientes_enmascarados", "ciudad") in imp_ciudad.impacted_columns

    # Traza 3: raw.envios.fecha_entrega_real -> stg_envios -> fct_envios.dias_entrega + promesa
    imp_envios = analyze_column_impact(
        models, "kipushop_raw.envios", "fecha_entrega_real", repo_root=REPO_ROOT
    )
    assert ("kipushop_marts.fct_envios", "dias_entrega") in imp_envios.impacted_columns
    assert ("kipushop_marts.fct_envios", "cumplio_promesa") in imp_envios.impacted_columns
    assert "cumplimiento_promesa_entrega" in imp_envios.impacted_glossary_terms


def test_h4_emits_valid_openlineage_v2_events(built_kipushop_h4: tuple[Path, Path]) -> None:
    db_path, manifest = built_kipushop_h4
    models = extract_dbt_lineage(manifest, db_path)
    events = build_openlineage_events(models)

    assert len(events) == 9  # 4 stg + 4 marts + 1 vista enmascarada
    by_job = {ev["job"]["name"]: ev for ev in events}

    fct_pedidos_ev = by_job["dbt.kipushop_marts.fct_pedidos"]
    assert fct_pedidos_ev["eventType"] == "COMPLETE"
    assert fct_pedidos_ev["run"]["runId"]
    assert len(fct_pedidos_ev["inputs"]) >= 3

    col_lineage = fct_pedidos_ev["outputs"][0]["facets"]["columnLineage"]["fields"]
    assert "monto_aprobado" in col_lineage
    assert any(
        f["name"] == "kipushop_stg.stg_pagos" and f["field"] == "monto_pagado"
        for f in col_lineage["monto_aprobado"]["inputFields"]
    )


def test_h4_control_plane_enforces_human_supervision_and_evidence(tmp_path: Path) -> None:
    audit_log = tmp_path / "auditoria" / "log.jsonl"
    passports_dir = tmp_path / "pasaportes"

    # 1) Evidencia incompleta (odcs_ok=False) -> NO puede certificarse
    incomplete = create_passport_proposal(
        dataset="kipushop_marts.fct_pedidos",
        dominio="pedidos",
        owner_negocio="dueno_pedidos@kipushop.example",
        owner_tecnico="GabouLC",
        catalogo_ok=True,
        privacidad_ok=True,
        odcs_ok=False,
        linaje_ok=True,
    )
    with pytest.raises(ValueError, match="evidencia incompleta"):
        record_human_decision(
            passport=incomplete,
            actor_humano="GabouLC",
            rol="revisor_independiente",
            decision="aprobado",
            justificacion="Intento con ODCS roto",
            agente_origen="agente_3_linaje",
            pr_ref="PR#5",
            audit_log_path=audit_log,
        )

    # 2) Un agente NO puede auto-certificar (D.S. 115-2025-PCM)
    complete = create_passport_proposal(
        dataset="kipushop_marts.fct_pedidos",
        dominio="pedidos",
        owner_negocio="dueno_pedidos@kipushop.example",
        owner_tecnico="GabouLC",
        catalogo_ok=True,
        privacidad_ok=True,
        odcs_ok=True,
        linaje_ok=True,
    )
    with pytest.raises(ValueError, match="Supervisión humana obligatoria"):
        record_human_decision(
            passport=complete,
            actor_humano="agente_3_linaje",
            rol="bot",
            decision="aprobado",
            justificacion="Auto-aprobación prohibida",
            agente_origen="agente_3_linaje",
            pr_ref="PR#5",
            audit_log_path=audit_log,
        )

    # 3) Con evidencia completa y firma humana -> pasa a 'certificado' y queda en log.jsonl
    certified = record_human_decision(
        passport=complete,
        actor_humano="GabouLC",
        rol="revisor_independiente",
        decision="aprobado",
        justificacion="Evidencia completa en CI: catálogo, privacidad, ODCS v3.2.0 y linaje OK.",
        agente_origen="agente_3_linaje",
        pr_ref="PR#5",
        audit_log_path=audit_log,
    )
    assert certified.estado == "certificado"
    assert certified.aprobacion_humana is not None
    assert certified.aprobacion_humana.actor_humano == "GabouLC"

    saved_path = save_passport(certified, passports_dir)
    assert saved_path.is_file()

    lines = audit_log.read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == 1
    entry = json.loads(lines[0])
    assert entry["actor_humano"] == "GabouLC"
    assert entry["decision"] == "aprobado"
    assert entry["evidencia_hash"] == complete.evidencia.evidencia_hash


def test_h4_agent3_generates_cross_domain_pr_dossier(
    built_kipushop_h4: tuple[Path, Path],
) -> None:
    db_path, manifest = built_kipushop_h4
    models = extract_dbt_lineage(manifest, db_path)

    dossier = build_pr_dossier(
        pr_ref="PR#5",
        source_table="kipushop_raw.pagos",
        source_column="monto_pagado",
        models=models,
        target_dataset="kipushop_marts.fct_pedidos",
        dominio="pedidos",
        owner_negocio="dueno_pedidos@kipushop.example",
        owner_tecnico="GabouLC",
        catalogo_ok=True,
        privacidad_ok=True,
        odcs_ok=True,
        repo_root=REPO_ROOT,
    )

    assert dossier.estado == "propuesta"
    assert dossier.cross_domain_decision_required is True
    assert "venta_neta_aprobada" in dossier.impacted_glossary_terms
    assert "kipushop_marts.fct_pedidos.monto_aprobado" in dossier.impacted_columns
    assert "Expediente Kipu DataGate (Agente 3" in dossier.markdown_comment
    assert "DEC-XXXX.md" in dossier.markdown_comment
