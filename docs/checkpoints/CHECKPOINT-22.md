# Checkpoint 22 — Seguridad

Fecha: 2026-10-19. Implementado y verificado técnicamente. Xavier autoriza el cierre y el inicio del 23 tras verificación propia del agente el 2026-10-19. Xavier autorizó cerrar el 21 tras validación propia del agente y comenzar el 22; el 21 quedó en `febfc0b`. Se cierra con el commit indicado al final; sin despliegue. La aprobación se basa en verificación técnica y no implica pruebas físicas de navegador.

## Entrega

Auditoría específica de IDOR, tenant leakage, JWT, acceso, Storage, prompt injection, XSS, CSRF, CORS, límites, secretos y subidas. Hallazgos/cobertura/límites en [SECURITY_AUDIT](../SECURITY_AUDIT.md), decisiones en [ADR-016](../decisions/ADR-016-transport-budgets-and-expiring-identities.md).

Se añaden presupuestos compartidos Redis, límites antes del parseo HTTP/WS, JSON estricto, vencimiento JWT en conexiones largas, errores sin input sensible y escáner local de secretos. PyJWT 2.15.1 y parches npm transitivos fijados en sus locks. Las verificaciones de autorización/RLS existentes se preservan. Sin tablas, migraciones, cambios de puntuación o mejoras de voz/IA aplazadas.

## Arquitectura

El dominio de identidad conserva un instante UTC de caducidad. Guard/política, contrato de contador, adaptadores Redis/memoria, decodificador y middleware se componen en bootstrap. Los repositorios siguen recibiendo contexto local de transacción y aplican predicados/RLS. No se introducen dependencias de HTTP/Redis en el dominio. La corrección de identidad es acotada al vencimiento de credenciales de las conexiones ya existentes.

## Verificación

| Comprobación | Resultado |
| --- | --- |
| Reproducción inicial | Nueve casos negativos reprodujeron fallos antes de sus correcciones: cinco de transporte/credencial, uno de error WS y tres tipos de subject JWT |
| Tipos y pruebas focalizadas | PASS; mypy 296 fuentes y grupo final de seguridad/autenticación 41/41 |
| Integración real | PASS: 78/78; seguridad real con adaptador JWT final: 5/5 |
| `npm run check` y backend final | PASS: lint/formato, mypy, TypeScript, 62 frontend, cuatro tests del escáner y build PWA de 64 recursos / 905,78 KiB. Backend final: 409/409 |
| Dependencias | npm: 0 avisos; pip-audit: 0 vulnerabilidades conocidas en 45 paquetes fijados, incluido desarrollo |
| Secretos | PASS; snapshot e historial de texto, sin valores impresos |
| E2E XSS/regresión | PASS: 22/22 en Edge, escritorio y Pixel 7; llamadas de texto/voz, benchmarks, selección, biblioteca, shell y XSS almacenado |
| E2E PWA producción | PASS: 8/8 en Edge/Chromium, cuatro layouts; 2,4 min |
| Inventario/enlaces | PASS: 13 creados, 35 modificados, 16 documentos y sus enlaces locales; sin cambios de esquema ni dependencias npm directas |

El `npm run check` completo seleccionó 406 pruebas backend. Tras ampliar el rechazo de subject JWT a tipos no textuales se repitieron lint, formato, mypy y toda la suite backend: 409 PASS. Frontend y build no cambiaron. La regresión de 22 casos precede al último endurecimiento del error WS/subject; los casos negativos nuevos, la integración de seguridad final y la PWA de producción cubren las fronteras finales.

La primera integración completa pasó 77/78: el único fallo era una expectativa incorrecta del inventario heredado (33 totales = 30 con RLS forzada + tres catálogos RBAC de sólo lectura). Se corrigieron prueba/documentos y se comprobaron privilegios reales. La siguiente repetición encontró la carrera del fixture de evaluación con el dispatcher vivo: el trigger rechazó correctamente modificar un resultado ya completado. Se aisló la creación atómica con reloj de prueba sin modificar el evaluador; ver [auditoría](../SECURITY_AUDIT.md#reproducir).

## QA del frontend

Recorrido: perfil de prueba con markup almacenado → login → saludo muestra texto literal → ningún SVG con onload ni diálogo → Cuenta / Mi perfil operativa; localStorage/sessionStorage vacíos. URL local `http://127.0.0.1:5173/app`; PWA de producción `http://127.0.0.1:4173`. Browser plugin no disponible: se utiliza Playwright/Edge ya instalado, sin dependencias de navegador nuevas. Escritorio 1365×900 y Pixel 7 393×800; la PWA añade layouts iPhone 13 e iPad Mini emulados en Chromium, sin afirmar WebKit o dispositivos físicos.

| Comprobación | Evidencia |
| --- | --- |
| Identidad de página | PASS: `/app`, título `Pein · Inicio`; ayuda PWA con título/ruta propios |
| Contenido visible | PASS: saludo y controles reales, sin pantalla vacía |
| Overlay | PASS: ausencia de overlay Vite |
| Consola | PASS: XSS y actualización sin errores/warnings de aplicación; los avisos de terminal NO_COLOR/FORCE_COLOR pertenecen al runner |
| Capturas | PASS: escritorio/móvil inspeccionados; markup literal legible sin desbordamiento horizontal; llamada móvil y fallback público inspeccionados |
| Interacción | PASS: login, Cuenta/Mi perfil; regresión de texto/voz, permisos, selección, aprendizaje y benchmarks; actualización PWA conserva llamada/borrador de otra pestaña |

Capturas fuera de Git: `C:/Users/<usuario>/AppData/Local/Temp/pein-checkpoint22-20261019/checkpoint-22-xss-desktop.png` y `checkpoint-22-xss-mobile.png`; repetición PWA en `C:/Users/<usuario>/AppData/Local/Temp/pein-checkpoint22-pwa-20261019/`. Los nombres `checkpoint-21-*` de esta última carpeta identifican la suite de regresión reutilizada. Los logs locales quedan en `.cache/checkpoint22-*`, ignorados por Git.

## Validación manual

- [ ] Login, creación/selección de organización y lectura/edición con perfiles autorizados; prácticas, voz, selección y biblioteca siguen operativos.
- [ ] Modificar IDs de otra empresa/participante no entrega datos; revocar una membresía impide nuevas operaciones.
- [ ] Perfil o título con marcado se muestra como texto y no ejecuta eventos; enlaces editoriales siguen limitados a HTTP(S).
- [ ] En una instancia aislada con cuotas bajas, obtener 429/Retry-After y recuperar acceso al expirar; evitar cambiar cuotas de usuarios reales durante la prueba.
- [ ] Con un token de vida corta en entorno controlado, esperar el vencimiento del WS y comprobar rechazo/reconexión autenticada, sin más turnos con la identidad antigua.
- [ ] Confirmar que datos privados no aparecen en caches del navegador; la ayuda PWA y actualizaciones mantienen el comportamiento del 21.
- [ ] Revisar y aceptar las limitaciones de hosting/red local/modelo real descritas en la auditoría antes de planificar producción.

## Inventario exacto

13 archivos creados y 35 modificados respecto a `febfc0b`. Sin dependencias npm directas nuevas ni cambios de esquema; PyJWT corregido y parches transitivos de lockfiles. Capturas/logs/auxiliares fuera de Git.

### Creados

- `backend/app/shared/http/json.py`
- `backend/app/shared/http/security.py`
- `backend/app/shared/http/websocket.py`
- `backend/app/shared/security/__init__.py`
- `backend/app/shared/security/rate_limits.py`
- `backend/tests/test_security_boundaries.py`
- `backend/tests/test_security_integration.py`
- `docs/SECURITY_AUDIT.md`
- `docs/checkpoints/CHECKPOINT-22.md`
- `docs/decisions/ADR-016-transport-budgets-and-expiring-identities.md`
- `frontend/e2e/security-boundaries.spec.ts`
- `scripts/security-scan.mjs`
- `scripts/security-scan.test.mjs`

### Modificados

- `.env.example`
- `README.md`
- `backend/app/ai/infrastructure/compatible.py`
- `backend/app/bootstrap/application.py`
- `backend/app/bootstrap/authentication.py`
- `backend/app/bootstrap/settings.py`
- `backend/app/identity/domain/models.py`
- `backend/app/identity/infrastructure/jwks.py`
- `backend/app/identity/infrastructure/supabase_identity.py`
- `backend/app/shared/errors.py`
- `backend/app/shared/http/errors.py`
- `backend/app/shared/http/request_context.py`
- `backend/app/simulations/api/routes.py`
- `backend/app/voice/api/routes.py`
- `backend/app/voice/application/workflow.py`
- `backend/pyproject.toml`
- `backend/tests/conftest.py`
- `backend/tests/test_evaluation_integration.py`
- `backend/tests/test_llm_provider.py`
- `backend/uv.lock`
- `docs/AI_ARCHITECTURE.md`
- `docs/ARCHITECTURE.md`
- `docs/DATABASE.md`
- `docs/DOMAIN.md`
- `docs/PROGRESS.md`
- `docs/ROADMAP.md`
- `docs/SECURITY.md`
- `docs/checkpoints/CHECKPOINT-18.md`
- `docs/checkpoints/CHECKPOINT-19.md`
- `docs/checkpoints/CHECKPOINT-20.md`
- `docs/checkpoints/CHECKPOINT-21.md`
- `docs/decisions/ADR-013-internal-replays-and-editorial-moments.md`
- `package-lock.json`
- `package.json`
- `scripts/tasks.mjs`

## Commit propuesto y cierre

```text
security: harden tenancy authentication and AI boundaries
```

Xavier autoriza expresamente que el agente valide el funcionamiento/desarrollo, cierre el checkpoint y comience el 23. Revisados los resultados de 409 pruebas backend, 78 de integración, 62 frontend, cuatro del escáner, 22 E2E, ocho PWA y cinco de seguridad real final; todos correctos. Se confirma que el código coincide con la base validada y que inventario, enlaces, locks y diff son correctos. Sólo se registra esta autorización de cierre; los límites de hosting, proveedor real y dispositivos físicos permanecen documentados.

CHECKPOINT 22 COMPLETADO — cierre aprobado por Xavier.
