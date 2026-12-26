# Política de seguridad y privacidad

## Datos 100 % sintéticos
Todos los datos, esquemas, clientes, pedidos, pagos y envíos de **KipuShop** son generados de forma sintética. Este repositorio **no contiene** datos personales reales ni información confidencial de ninguna organización.

## Controles preventivos en CI/CD
- **Escaneo de secretos:** Gitleaks analiza automáticamente cada *push* y *Pull Request*.
- **Cero PII hacia agentes:** los agentes de gobierno trabajan únicamente con metadatos, esquemas y estadísticas agregadas; nunca leen filas crudas.
- **Permisos mínimos:** los workflows de GitHub Actions operan con `permissions: contents: read`.

## Reporte de vulnerabilidades o secretos accidentales
Si detectas un problema de seguridad, una dependencia vulnerable o un posible secreto expuesto:
1. **No** abras un issue público con el detalle sensible.
2. Usa **GitHub Security Advisories** (pestaña *Security → Report a vulnerability*) o contacta al mantenedor directamente desde el perfil [`@GabouLC`](https://github.com/GabouLC).
