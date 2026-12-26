"""Pruebas base del hito H0 (Fundación de Kipu DataGate)."""

from pathlib import Path

import kipu_datagate

REPO_ROOT = Path(__file__).resolve().parents[1]


def test_package_metadata_and_domains() -> None:
    assert kipu_datagate.__version__ == "0.1.0"
    assert kipu_datagate.KIPUSHOP_DOMAINS == ("clientes", "pedidos", "pagos", "envios")
    assert kipu_datagate.SENSITIVITY_LEVELS == ("publico", "interno", "personal", "sensible")


def test_governance_directories_exist() -> None:
    expected_dirs = [
        REPO_ROOT / "catalogo",
        REPO_ROOT / "contratos",
        REPO_ROOT / "pasaportes",
        REPO_ROOT / "auditoria",
        REPO_ROOT / "docs" / "decisiones",
        REPO_ROOT / ".github" / "workflows",
    ]
    for directory in expected_dirs:
        assert directory.is_dir(), f"Falta el directorio de gobierno: {directory}"

    for domain in kipu_datagate.KIPUSHOP_DOMAINS:
        domain_dir = REPO_ROOT / "catalogo" / domain
        assert domain_dir.is_dir(), f"Falta la carpeta del dominio KipuShop: {domain_dir}"


def test_core_architecture_decisions_exist() -> None:
    decisions_dir = REPO_ROOT / "docs" / "decisiones"
    assert (decisions_dir / "DEC-0001-datos-sinteticos-y-dos-carriles.md").is_file()
    assert (decisions_dir / "DEC-0002-arquitectura-hibrida-costo-cero.md").is_file()
