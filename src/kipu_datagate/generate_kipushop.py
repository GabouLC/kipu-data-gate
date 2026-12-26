"""Generador reproducible de datos 100 % sintéticos para KipuShop en DuckDB.

Crea el esquema ``kipushop_raw`` con 4 tablas (clientes, pedidos, pagos, envios)
e inyecta errores de calidad controlados para validar reglas de gobierno,
contratos ODCS y pruebas de dbt en los hitos siguientes.
"""

from __future__ import annotations

import argparse
import random
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

import duckdb
from faker import Faker

CIUDADES_PERU = ("Lima", "Arequipa", "Trujillo", "Cusco", "Piura", "Chiclayo")
SEGMENTOS = ("estandar", "frecuente", "vip")
CANALES = ("web", "app_ios", "app_android")
ESTADOS_PEDIDO = ("pagado", "entregado", "cancelado", "en_camino")
METODOS_PAGO = ("tarjeta", "yape", "plin", "transferencia")
OPERADORES = ("Olva", "Shalom", "Urbano", "KipuExpress")


@dataclass(frozen=True)
class GenerationSummary:
    """Resumen de conteos generados en kipushop_raw."""

    db_path: Path
    clientes_rows: int
    pedidos_rows: int
    pagos_rows: int
    envios_rows: int


def _random_dni(rng: random.Random) -> str:
    return f"{rng.randint(10_000_000, 79_999_999)}"


def generate_kipushop_db(db_path: str | Path, seed: int = 42) -> GenerationSummary:
    """Genera las 4 tablas de kipushop_raw en el archivo DuckDB indicado."""
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)

    rng = random.Random(seed)
    fake = Faker("es_ES")
    fake.seed_instance(seed)

    base_start = datetime(2026, 1, 1, 9, 0, 0)

    # 1) CLIENTES (200 base + 15 cambios históricos SCD2 + 3 duplicados exactos = 218 filas)
    clientes_rows: list[tuple] = []
    valid_client_ids: list[str] = []

    for i in range(1, 201):
        cid = f"CLI-{i:04d}"
        valid_client_ids.append(cid)
        dni = _random_dni(rng)
        nombre = fake.name()
        email = f"cliente{i}@kipushop-demo.pe"
        telefono = f"9{rng.randint(10_000_000, 99_999_999)}"
        ciudad = rng.choice(CIUDADES_PERU)
        direccion = f"Av. {fake.street_name()} {rng.randint(100, 999)}"
        segmento = rng.choice(SEGMENTOS)
        created_at = base_start + timedelta(days=rng.randint(0, 60))
        updated_at = created_at

        # Errores inyectados en clientes (deterministas)
        if i <= 5:
            dni = f"ABC{i}"  # DNI mal formado (5 filas)
        elif 6 <= i <= 7:
            email = None  # Email nulo (2 filas)
        elif 8 <= i <= 9:
            email = f"correo_invalido_{i}"  # Email sin @ (2 filas)

        clientes_rows.append(
            (cid, dni, nombre, email, telefono, ciudad, direccion, segmento, updated_at, created_at)
        )

        # Cambios de ciudad para 15 clientes (ejercita SCD Tipo 2 en marts)
        if 20 <= i < 35:
            nueva_ciudad = "Arequipa" if ciudad != "Arequipa" else "Cusco"
            nueva_dir = f"Jr. {fake.street_name()} {rng.randint(100, 999)}"
            cambio_at = created_at + timedelta(days=rng.randint(45, 90))
            clientes_rows.append(
                (
                    cid,
                    dni,
                    nombre,
                    email,
                    telefono,
                    nueva_ciudad,
                    nueva_dir,
                    "frecuente",
                    cambio_at,
                    created_at,
                )
            )

    # 3 duplicados exactos de (cliente_id, updated_at)
    for dup_idx in (0, 1, 2):
        clientes_rows.append(clientes_rows[dup_idx])

    # 2) PEDIDOS (500 base + 3 huérfanos + 3 duplicados = 506 filas)
    pedidos_rows: list[tuple] = []
    valid_pedidos_meta: list[tuple[str, datetime, float]] = []

    for i in range(1, 501):
        pid = f"PED-{i:05d}"
        cid = rng.choice(valid_client_ids)
        fecha_pedido = base_start + timedelta(days=rng.randint(10, 180), hours=rng.randint(0, 23))
        canal = rng.choice(CANALES)
        estado = rng.choice(ESTADOS_PEDIDO)
        monto = round(rng.uniform(25.0, 950.0), 2)

        # 4 montos negativos o cero
        if i <= 4:
            monto = round(-1 * rng.uniform(10.0, 100.0), 2) if i <= 3 else 0.0

        pedidos_rows.append((pid, cid, fecha_pedido, canal, estado, "PEN", monto, fecha_pedido))
        if monto > 0:
            valid_pedidos_meta.append((pid, fecha_pedido, monto))

    # 3 pedidos huérfanos (cliente_id inexistente)
    for j in range(1, 4):
        pid = f"PED-9900{j}"
        fecha_h = base_start + timedelta(days=100 + j)
        pedidos_rows.append(
            (pid, f"CLI-999{j}", fecha_h, "web", "pagado", "PEN", 120.50, fecha_h)
        )

    # 3 pedidos con pedido_id duplicado
    for dup_idx in (10, 11, 12):
        pedidos_rows.append(pedidos_rows[dup_idx])

    # 3) PAGOS (1 por pedido válido + 80 con 2 intentos + 4 negativos + 3 fechas imposibles)
    pagos_rows: list[tuple] = []
    pago_seq = 1

    for idx, (pid, fecha_pedido, monto) in enumerate(valid_pedidos_meta):
        # Primeros 80 pedidos tienen 2 intentos (1 rechazado + 1 aprobado) -> prueba anti-fan-out
        if idx < 80:
            pagos_rows.append(
                (
                    f"PAG-{pago_seq:05d}",
                    pid,
                    fecha_pedido + timedelta(minutes=5),
                    rng.choice(METODOS_PAGO),
                    "rechazado",
                    monto,
                )
            )
            pago_seq += 1

        fecha_pago = fecha_pedido + timedelta(minutes=rng.randint(10, 120))
        estado_pago = "aprobado" if idx % 15 != 0 else "reembolsado"
        monto_pagado = monto

        # 4 montos negativos inyectados
        if 80 <= idx < 84:
            monto_pagado = -50.0
        # 3 pagos con fecha anterior al pedido (fecha imposible)
        elif 84 <= idx < 87:
            fecha_pago = fecha_pedido - timedelta(days=2)

        pagos_rows.append(
            (
                f"PAG-{pago_seq:05d}",
                pid,
                fecha_pago,
                rng.choice(METODOS_PAGO),
                estado_pago,
                monto_pagado,
            )
        )
        pago_seq += 1

    # 4) ENVIOS (460 filas; errores inyectados: 4 fechas imposibles + 3 operadores nulos)
    envios_rows: list[tuple] = []
    for idx, (pid, fecha_pedido, _) in enumerate(valid_pedidos_meta[:460], start=1):
        eid = f"ENV-{idx:05d}"
        operador: str | None = rng.choice(OPERADORES)
        ciudad_destino = rng.choice(CIUDADES_PERU)
        fecha_despacho = fecha_pedido + timedelta(days=1)
        fecha_prometida = fecha_despacho + timedelta(days=rng.randint(2, 5))
        fecha_entrega = fecha_despacho + timedelta(days=rng.randint(1, 6))
        estado_envio = "entregado"

        if idx <= 4:
            # Fecha de entrega anterior al despacho (imposible)
            fecha_entrega = fecha_despacho - timedelta(days=3)
        elif 5 <= idx <= 7:
            # Operador logístico nulo
            operador = None

        envios_rows.append(
            (
                eid,
                pid,
                operador,
                ciudad_destino,
                fecha_despacho,
                fecha_prometida,
                fecha_entrega,
                estado_envio,
            )
        )

    # Carga limpia en DuckDB (esquema kipushop_raw)
    con = duckdb.connect(str(path))
    try:
        con.execute("CREATE SCHEMA IF NOT EXISTS kipushop_raw;")
        con.execute("DROP TABLE IF EXISTS kipushop_raw.clientes;")
        con.execute("DROP TABLE IF EXISTS kipushop_raw.pedidos;")
        con.execute("DROP TABLE IF EXISTS kipushop_raw.pagos;")
        con.execute("DROP TABLE IF EXISTS kipushop_raw.envios;")

        con.execute(
            """
            CREATE TABLE kipushop_raw.clientes (
                cliente_id VARCHAR,
                dni VARCHAR,
                nombre_completo VARCHAR,
                email VARCHAR,
                telefono VARCHAR,
                ciudad VARCHAR,
                direccion VARCHAR,
                segmento VARCHAR,
                updated_at TIMESTAMP,
                created_at TIMESTAMP
            );
            """
        )
        con.executemany(
            "INSERT INTO kipushop_raw.clientes VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            clientes_rows,
        )

        con.execute(
            """
            CREATE TABLE kipushop_raw.pedidos (
                pedido_id VARCHAR,
                cliente_id VARCHAR,
                fecha_pedido TIMESTAMP,
                canal VARCHAR,
                estado_pedido VARCHAR,
                moneda VARCHAR,
                monto_total DOUBLE,
                created_at TIMESTAMP
            );
            """
        )
        con.executemany(
            "INSERT INTO kipushop_raw.pedidos VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            pedidos_rows,
        )

        con.execute(
            """
            CREATE TABLE kipushop_raw.pagos (
                pago_id VARCHAR,
                pedido_id VARCHAR,
                fecha_pago TIMESTAMP,
                metodo_pago VARCHAR,
                estado_pago VARCHAR,
                monto_pagado DOUBLE
            );
            """
        )
        con.executemany(
            "INSERT INTO kipushop_raw.pagos VALUES (?, ?, ?, ?, ?, ?)",
            pagos_rows,
        )

        con.execute(
            """
            CREATE TABLE kipushop_raw.envios (
                envio_id VARCHAR,
                pedido_id VARCHAR,
                operador_logistico VARCHAR,
                ciudad_destino VARCHAR,
                fecha_despacho TIMESTAMP,
                fecha_prometida TIMESTAMP,
                fecha_entrega_real TIMESTAMP,
                estado_envio VARCHAR
            );
            """
        )
        con.executemany(
            "INSERT INTO kipushop_raw.envios VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            envios_rows,
        )
    finally:
        con.close()

    return GenerationSummary(
        db_path=path,
        clientes_rows=len(clientes_rows),
        pedidos_rows=len(pedidos_rows),
        pagos_rows=len(pagos_rows),
        envios_rows=len(envios_rows),
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Genera kipushop_raw en DuckDB (100 % sintético).")
    parser.add_argument(
        "--db",
        default="data/kipushop.duckdb",
        help="Ruta del archivo DuckDB de salida (default: data/kipushop.duckdb).",
    )
    parser.add_argument("--seed", type=int, default=42, help="Semilla aleatoria (default: 42).")
    args = parser.parse_args()

    summary = generate_kipushop_db(args.db, seed=args.seed)
    print(
        f"KipuShop raw generado en {summary.db_path}: "
        f"clientes={summary.clientes_rows}, pedidos={summary.pedidos_rows}, "
        f"pagos={summary.pagos_rows}, envios={summary.envios_rows}"
    )


if __name__ == "__main__":
    main()
