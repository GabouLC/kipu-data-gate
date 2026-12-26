"""Kipu DataGate: gobierno de datos como código para KipuShop."""

__version__ = "0.1.0"

KIPUSHOP_DOMAINS: tuple[str, ...] = (
    "clientes",
    "pedidos",
    "pagos",
    "envios",
)

SENSITIVITY_LEVELS: tuple[str, ...] = (
    "publico",
    "interno",
    "personal",
    "sensible",
)
