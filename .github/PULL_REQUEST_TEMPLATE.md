## Resumen del cambio
<!-- Explica qué dataset, regla, contrato o modelo de KipuShop cambia y por qué. -->

## Compuerta de Gobierno de Datos (DataGate Checklist)
- [ ] **Dominio y dueño:** todo dataset nuevo o modificado tiene dominio (`clientes`, `pedidos`, `pagos`, `envios`) y dueño asignado en `catalogo/`.
- [ ] **Privacidad (Ley N.° 29733 / D.S. N.° 016-2024-JUS):** todas las columnas nuevas tienen nivel de sensibilidad (`publico`, `interno`, `personal`, `sensible`).
- [ ] **Cero PII en agentes / repo:** confirmo que solo se usan datos sintéticos y que ningún agente procesa filas crudas.
- [ ] **Contrato ODCS v3.2.0:** el contrato en `contratos/` está actualizado y no introduce *breaking changes* sin decisión aprobada.
- [ ] **Linaje e impacto:** se revisaron las columnas impactadas aguas abajo (si aplica cambio SQL).
- [ ] **Supervisión humana (Ley N.° 31814 / D.S. N.° 115-2025-PCM):** si un agente propuso cambios, un revisor humano distinto al autor verifica y aprueba.

## Evidencia de pruebas
```text
<!-- Pega aquí la salida real de pytest / dbt test / datacontract test -->
```
