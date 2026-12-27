"""Agente 3: Linaje, análisis de impacto y expediente automático de Pull Request.

Ensambla evidencia de catálogo, privacidad, contratos ODCS v3.2.0 y linaje
columna a columna (SQLGlot -> OpenLineage) en un comentario Markdown para PR
y un borrador de pasaporte JSON, siempre en estado ``propuesta``.
"""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict

from kipu_datagate.control_plane import DatasetPassport, create_passport_proposal
from kipu_datagate.lineage import ImpactReport, ModelLineage, analyze_column_impact


class PrDossierProposal(BaseModel):
    """Expediente de gobierno propuesto por el Agente 3 para revisión humana en PR."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    pr_ref: str
    changed_column: str
    impacted_columns: tuple[str, ...]
    impacted_glossary_terms: tuple[str, ...]
    cross_domain_decision_required: bool
    passport_draft: DatasetPassport
    markdown_comment: str
    estado: Literal["propuesta"] = "propuesta"
    requiere_aprobacion_de: tuple[str, ...] = ("revisor_independiente",)


def _infer_domains_touched(columns: tuple[tuple[str, str], ...]) -> set[str]:
    domains: set[str] = set()
    for tbl, _ in columns:
        if "clientes" in tbl:
            domains.add("clientes")
        if "pedidos" in tbl:
            domains.add("pedidos")
        if "pagos" in tbl:
            domains.add("pagos")
        if "envios" in tbl:
            domains.add("envios")
    return domains


def build_pr_dossier(
    pr_ref: str,
    source_table: str,
    source_column: str,
    models: list[ModelLineage],
    target_dataset: str,
    dominio: str,
    owner_negocio: str,
    owner_tecnico: str,
    catalogo_ok: bool,
    privacidad_ok: bool,
    odcs_ok: bool,
    columnas_pii: tuple[str, ...] = (),
    repo_root: str | Path | None = None,
) -> PrDossierProposal:
    """Genera borrador de pasaporte y comentario Markdown de impacto para un PR."""
    impact: ImpactReport = analyze_column_impact(
        models=models,
        source_table=source_table,
        source_column=source_column,
        repo_root=repo_root,
    )
    impacted_fqns = tuple(f"{tbl}.{col}" for tbl, col in impact.impacted_columns)
    domains_touched = _infer_domains_touched(impact.impacted_columns)
    cross_domain = len(domains_touched) > 1

    passport = create_passport_proposal(
        dataset=target_dataset,
        dominio=dominio,
        owner_negocio=owner_negocio,
        owner_tecnico=owner_tecnico,
        catalogo_ok=catalogo_ok,
        privacidad_ok=privacidad_ok,
        odcs_ok=odcs_ok,
        linaje_ok=len(impacted_fqns) > 0,
        columnas_pii=columnas_pii,
    )

    impact_lines = (
        "\n".join(f"- `{item}`" for item in impacted_fqns)
        if impacted_fqns
        else "- Sin columnas dependientes detectadas aguas abajo."
    )
    glossary_line = (
        ", ".join(f"`{t}`" for t in impact.impacted_glossary_terms)
        if impact.impacted_glossary_terms
        else "Ninguno"
    )
    cross_domain_note = (
        "Sí — requiere borrador de decisión `docs/decisiones/DEC-XXXX.md` "
        f"(dominios impactados: {', '.join(sorted(domains_touched))})."
        if cross_domain
        else "No (impacto contenido en un solo dominio)."
    )

    markdown = (
        f"## Expediente Kipu DataGate (Agente 3 · estado: `propuesta`)\n\n"
        f"- **PR:** `{pr_ref}`\n"
        f"- **Dataset objetivo:** `{target_dataset}` (dominio `{dominio}`)\n"
        f"- **Columna evaluada:** `{source_table}.{source_column}`\n"
        f"- **Hash de evidencia:** `{passport.evidencia.evidencia_hash}`\n\n"
        f"### Estado de compuertas\n"
        f"| Compuerta | Estado |\n"
        f"| :--- | :--- |\n"
        f"| Catálogo YAML | {'OK' if catalogo_ok else 'FALLA'} |\n"
        f"| Privacidad (Ley 29733 / D.S. 016-2024-JUS) | {'OK' if privacidad_ok else 'FALLA'} |\n"
        f"| Contrato ODCS v3.2.0 | {'OK' if odcs_ok else 'FALLA'} |\n"
        f"| Linaje SQLGlot → OpenLineage | {'OK' if impacted_fqns else 'FALLA'} |\n\n"
        f"### Columnas impactadas aguas abajo\n"
        f"{impact_lines}\n\n"
        f"- **Métricas de glosario impactadas:** {glossary_line}\n"
        f"- **¿Impacto multi-dominio?:** {cross_domain_note}\n"
        f"- **Decisión humana pendiente:** revisión y aprobación de `CODEOWNERS` "
        f"antes de pasar a `certificado`.\n"
    )

    return PrDossierProposal(
        pr_ref=pr_ref,
        changed_column=f"{source_table}.{source_column}",
        impacted_columns=impacted_fqns,
        impacted_glossary_terms=impact.impacted_glossary_terms,
        cross_domain_decision_required=cross_domain,
        passport_draft=passport,
        markdown_comment=markdown,
    )
