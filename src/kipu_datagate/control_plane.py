"""Plano de control: pasaportes por dataset, certificación humana y auditoria/log.jsonl.

Alineado a la supervisión humana exigida por la Ley N.° 31814 y su Reglamento
(D.S. N.° 115-2025-PCM). Ningún agente puede auto-certificar un dataset.
"""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

CertificationState = Literal["propuesta", "revisado", "certificado"]
HumanDecision = Literal["aprobado", "rechazado"]


class PassportEvidence(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    catalogo_ok: bool
    privacidad_ok: bool
    odcs_ok: bool
    linaje_ok: bool
    columnas_pii: tuple[str, ...] = ()
    evidencia_hash: str = ""

    @property
    def is_complete(self) -> bool:
        return all((self.catalogo_ok, self.privacidad_ok, self.odcs_ok, self.linaje_ok))


class HumanApproval(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    actor_humano: str = Field(min_length=2)
    rol: str = Field(min_length=2)
    decision: HumanDecision
    justificacion: str = Field(min_length=5)
    timestamp_utc: str


class DatasetPassport(BaseModel):
    """Pasaporte de gobierno de un dataset en Kipu DataGate."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    dataset: str
    dominio: str
    owner_negocio: str
    owner_tecnico: str
    estado: CertificationState = "propuesta"
    evidencia: PassportEvidence
    aprobacion_humana: HumanApproval | None = None
    actualizado_utc: str


class AuditLogEntry(BaseModel):
    """Registro append-only de supervisión humana en auditoria/log.jsonl."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    timestamp_utc: str
    actor_humano: str
    rol: str
    agente_origen: str
    activo: str
    pr_ref: str
    decision: HumanDecision
    justificacion: str
    evidencia_hash: str


def compute_evidence_hash(payload: dict) -> str:
    canonical = json.dumps(payload, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:16]


def create_passport_proposal(
    dataset: str,
    dominio: str,
    owner_negocio: str,
    owner_tecnico: str,
    catalogo_ok: bool,
    privacidad_ok: bool,
    odcs_ok: bool,
    linaje_ok: bool,
    columnas_pii: tuple[str, ...] = (),
) -> DatasetPassport:
    """Crea un pasaporte siempre en estado 'propuesta' con hash de evidencia."""
    now_iso = datetime.now(UTC).isoformat().replace("+00:00", "Z")
    ev_hash = compute_evidence_hash(
        {
            "dataset": dataset,
            "catalogo_ok": catalogo_ok,
            "privacidad_ok": privacidad_ok,
            "odcs_ok": odcs_ok,
            "linaje_ok": linaje_ok,
            "columnas_pii": list(columnas_pii),
        }
    )
    return DatasetPassport(
        dataset=dataset,
        dominio=dominio,
        owner_negocio=owner_negocio,
        owner_tecnico=owner_tecnico,
        estado="propuesta",
        evidencia=PassportEvidence(
            catalogo_ok=catalogo_ok,
            privacidad_ok=privacidad_ok,
            odcs_ok=odcs_ok,
            linaje_ok=linaje_ok,
            columnas_pii=columnas_pii,
            evidencia_hash=ev_hash,
        ),
        aprobacion_humana=None,
        actualizado_utc=now_iso,
    )


def _assert_human_actor(actor: str) -> None:
    normalized = actor.strip().lower()
    forbidden_prefixes = ("agente", "agent", "bot", "ai_", "llm", "github-actions")
    if not normalized or any(normalized.startswith(pref) for pref in forbidden_prefixes):
        raise ValueError(
            f"Supervisión humana obligatoria (D.S. 115-2025-PCM): "
            f"'{actor}' no es un revisor humano válido."
        )


def record_human_decision(
    passport: DatasetPassport,
    actor_humano: str,
    rol: str,
    decision: HumanDecision,
    justificacion: str,
    agente_origen: str,
    pr_ref: str,
    audit_log_path: str | Path,
) -> DatasetPassport:
    """Aplica la decisión humana al pasaporte y registra evidencia en auditoria/log.jsonl."""
    _assert_human_actor(actor_humano)

    if decision == "aprobado" and not passport.evidencia.is_complete:
        raise ValueError(
            f"No se puede certificar '{passport.dataset}': evidencia incompleta "
            f"({passport.evidencia.model_dump()})."
        )

    now_iso = datetime.now(UTC).isoformat().replace("+00:00", "Z")
    approval = HumanApproval(
        actor_humano=actor_humano,
        rol=rol,
        decision=decision,
        justificacion=justificacion,
        timestamp_utc=now_iso,
    )
    new_state: CertificationState = "certificado" if decision == "aprobado" else "propuesta"

    updated = DatasetPassport(
        dataset=passport.dataset,
        dominio=passport.dominio,
        owner_negocio=passport.owner_negocio,
        owner_tecnico=passport.owner_tecnico,
        estado=new_state,
        evidencia=passport.evidencia,
        aprobacion_humana=approval,
        actualizado_utc=now_iso,
    )

    log_entry = AuditLogEntry(
        timestamp_utc=now_iso,
        actor_humano=actor_humano,
        rol=rol,
        agente_origen=agente_origen,
        activo=passport.dataset,
        pr_ref=pr_ref,
        decision=decision,
        justificacion=justificacion,
        evidencia_hash=passport.evidencia.evidencia_hash,
    )
    log_path = Path(audit_log_path)
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("a", encoding="utf-8") as fh:
        fh.write(log_entry.model_dump_json() + "\n")

    return updated


def save_passport(passport: DatasetPassport, output_dir: str | Path) -> Path:
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    safe_name = passport.dataset.replace(".", "_") + ".json"
    out_path = out_dir / safe_name
    out_path.write_text(passport.model_dump_json(indent=2), encoding="utf-8")
    return out_path
