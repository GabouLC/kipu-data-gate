"""Agente 1: Documentador y Clasificador sin PII (Ley N.° 29733 / D.S. N.° 016-2024-JUS).

Recibe exclusivamente ``ColumnProfile`` (metadatos y proporciones agregadas),
nunca filas crudas ni conexiones a base de datos. Todas sus entregas nacen en
estado ``propuesta`` y requieren aprobación humana de Dueño de Dominio y Privacidad.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict

from kipu_datagate.catalog_validator import MaskingPolicy
from kipu_datagate.profiler import ColumnProfile

SENSIBLE_KEYWORDS = (
    "ingreso",
    "salario",
    "sueldo",
    "renta",
    "salud",
    "diagnostico",
    "enfermedad",
    "biometr",
    "huella",
    "religion",
    "etnia",
    "sindicato",
    "politica",
)

PERSONAL_PATTERNS: dict[str, tuple[MaskingPolicy, str]] = {
    "dni": ("parcial", "Documento de identidad (dato personal identificativo)."),
    "documento": ("parcial", "Número de documento identificativo de persona natural."),
    "email": ("parcial", "Correo electrónico de contacto personal."),
    "correo": ("parcial", "Correo electrónico de contacto personal."),
    "telefono": ("parcial", "Número telefónico personal."),
    "celular": ("parcial", "Número celular personal."),
    "nombre": ("hash_sha256", "Nombre personal identificativo del titular."),
    "apellido": ("hash_sha256", "Apellido personal identificativo del titular."),
    "direccion": ("redactado", "Dirección domiciliaria personal."),
    "domicilio": ("redactado", "Dirección domiciliaria personal."),
    "nacimiento": ("parcial", "Fecha de nacimiento del titular."),
}

PUBLICO_KEYWORDS = (
    "ciudad",
    "pais",
    "moneda",
    "canal",
    "metodo_pago",
    "operador_logistico",
    "categoria",
    "distrito",
)


class ClassificationProposal(BaseModel):
    """Propuesta de metadatos y sensibilidad generada por el Agente 1."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    table_name: str
    column_name: str
    estado: Literal["propuesta"] = "propuesta"
    sensibilidad: Literal["publico", "interno", "personal", "sensible"]
    enmascaramiento_sugerido: MaskingPolicy
    termino_glosario_sugerido: str | None
    descripcion_borrador: str
    evidencia: str
    requiere_aprobacion_de: tuple[str, ...] = ("owner_dominio", "privacidad")


def classify_column(profile: ColumnProfile) -> ClassificationProposal:
    """Propone nivel de sensibilidad, enmascaramiento y descripción sin leer filas PII."""
    col = profile.column_name.lower()

    # 1) Datos sensibles (Art. 2.5 Ley N.° 29733: ingresos, salud, biometría, etc.)
    for kw in SENSIBLE_KEYWORDS:
        if kw in col:
            return ClassificationProposal(
                table_name=profile.table_name,
                column_name=profile.column_name,
                sensibilidad="sensible",
                enmascaramiento_sugerido="redactado",
                termino_glosario_sugerido="dato_sensible_ley_29733",
                descripcion_borrador=(
                    f"Columna '{profile.column_name}' clasificada como dato sensible "
                    "(protección reforzada bajo Art. 2.5 de la Ley N.° 29733)."
                ),
                evidencia=f"Patrón semántico sensible '{kw}' en nombre de columna.",
            )

    # 2) Evidencia estadística agregada de PII (detecta incluso nombres opacos como 'doc_ref')
    if profile.match_dni_pct >= 0.70:
        return ClassificationProposal(
            table_name=profile.table_name,
            column_name=profile.column_name,
            sensibilidad="personal",
            enmascaramiento_sugerido="parcial",
            termino_glosario_sugerido="dato_personal_ley_29733",
            descripcion_borrador=(
                f"Identificador compatible con DNI peruano (8 dígitos) en '{profile.column_name}'."
            ),
            evidencia=(
                f"Perfil agregado: match_dni_pct={profile.match_dni_pct:.0%} "
                "(sin lectura de valores reales)."
            ),
        )

    if profile.match_email_pct >= 0.70:
        return ClassificationProposal(
            table_name=profile.table_name,
            column_name=profile.column_name,
            sensibilidad="personal",
            enmascaramiento_sugerido="parcial",
            termino_glosario_sugerido="dato_personal_ley_29733",
            descripcion_borrador=(
                f"Correo electrónico personal detectado en '{profile.column_name}'."
            ),
            evidencia=(
                f"Perfil agregado: match_email_pct={profile.match_email_pct:.0%} "
                "(sin lectura de valores reales)."
            ),
        )

    if profile.match_phone_pe_pct >= 0.70:
        return ClassificationProposal(
            table_name=profile.table_name,
            column_name=profile.column_name,
            sensibilidad="personal",
            enmascaramiento_sugerido="parcial",
            termino_glosario_sugerido="dato_personal_ley_29733",
            descripcion_borrador=(
                f"Teléfono celular peruano (9 dígitos) detectado en '{profile.column_name}'."
            ),
            evidencia=(
                f"Perfil agregado: match_phone_pe_pct={profile.match_phone_pe_pct:.0%} "
                "(sin lectura de valores reales)."
            ),
        )

    # 3) Patrones nominales de dato personal (ej. nombre_completo, direccion, fecha_nacimiento)
    for kw, (mask, desc) in PERSONAL_PATTERNS.items():
        if kw in col:
            return ClassificationProposal(
                table_name=profile.table_name,
                column_name=profile.column_name,
                sensibilidad="personal",
                enmascaramiento_sugerido=mask,
                termino_glosario_sugerido="dato_personal_ley_29733",
                descripcion_borrador=desc,
                evidencia=f"Patrón nominal de dato personal '{kw}' (tipo {profile.data_type}).",
            )

    # 4) Catálogos y atributos públicos de negocio
    for kw in PUBLICO_KEYWORDS:
        if kw in col:
            return ClassificationProposal(
                table_name=profile.table_name,
                column_name=profile.column_name,
                sensibilidad="publico",
                enmascaramiento_sugerido="ninguno",
                termino_glosario_sugerido=None,
                descripcion_borrador=(
                    f"Atributo descriptivo público '{profile.column_name}' ({profile.data_type})."
                ),
                evidencia=f"Atributo de catálogo no identificativo ('{kw}').",
                requiere_aprobacion_de=("owner_dominio",),
            )

    # 5) Por defecto: interno operativo (IDs, montos, timestamps, flags)
    return ClassificationProposal(
        table_name=profile.table_name,
        column_name=profile.column_name,
        sensibilidad="interno",
        enmascaramiento_sugerido="ninguno",
        termino_glosario_sugerido=None,
        descripcion_borrador=(
            f"Campo operativo interno '{profile.column_name}' ({profile.data_type})."
        ),
        evidencia=(
            f"Sin señales de PII (dni={profile.match_dni_pct:.0%}, "
            f"email={profile.match_email_pct:.0%}, tel={profile.match_phone_pe_pct:.0%})."
        ),
        requiere_aprobacion_de=("owner_dominio",),
    )


def classify_table_profiles(profiles: list[ColumnProfile]) -> list[ClassificationProposal]:
    """Genera propuestas en estado 'propuesta' para todas las columnas perfiladas."""
    return [classify_column(p) for p in profiles]
