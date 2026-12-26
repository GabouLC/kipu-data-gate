# DEC-0001 · Datos sintéticos (KipuShop) y separación total del entorno laboral

- **Estado:** aceptada (actualizada)
- **Fecha:** 2026-12-25
- **Decide:** Gabriel

## Contexto
Este proyecto sirve para aprender gobierno de datos construyendo y mostrarlo en público (GitHub y LinkedIn). Como mi trabajo también está en el área de datos, existe el riesgo de mezclar información confidencial o siquiera parecer cercano al rubro laboral.

## Decisión
- El dominio ficticio es **KipuShop**, un e-commerce peruano 100 % sintético (`clientes`, `pedidos`, `pagos`, `envios`), alejado por completo de sectores regulados como seguros o crédito.
- Todos los datos se generan con `Faker` o a mano, con errores de calidad inyectados a propósito.
- No se usan datos, documentos, nombres, códigos, reglas, cuentas ni conectores laborales.
- Solo se usan estándares públicos (DAMA-DMBOK2, ODCS v3.2.0, OpenLineage) y normativa pública peruana (Ley 29733 / D.S. 016-2024-JUS y Ley 31814 / D.S. 115-2025-PCM).
- GitHub opera exclusivamente con la cuenta personal **`GabouLC`**, GCP con la cuenta personal dedicada en un proyecto exclusivo, y se revisan secretos antes de cualquier push.

## Consecuencias
- Puedo publicar el repositorio, capturas y demos en LinkedIn sin riesgo de confidencialidad ni conflicto de rubros.
- El e-commerce sintético resulta universalmente comprensible para cualquier audiencia técnica y mantiene riqueza real de gobierno (PII, dinero, claves foráneas, SCD2 y calidad).
