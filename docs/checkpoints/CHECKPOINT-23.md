# Checkpoint 23 — Observabilidad y performance

Entrega: 2026-10-19. Cierre aprobado el 2026-10-20 tras verificación técnica propia del agente, expresamente autorizada por Xavier. Xavier autoriza verificar y cerrar el 22 (`7261a54`) y comenzar el 23. Xavier autoriza su commit y el inicio del 24; sin despliegue.

## Entrega

Logs estructurados/correlacionados, almacenamiento privado consultable de `ai_runs`, latencia/uso disponible de LLM y voz, medidas SQL/HTTP/WS/jobs y tracker de errores sustituible. Cola acotada y best-effort fuera de transacciones de negocio, sin contenido privado. [Observabilidad](../OBSERVABILITY.md) y [ADR-017](../decisions/ADR-017-private-telemetry-and-measured-query-budgets.md) recogen permisos, contratos, operación y límites.

Se mide antes de optimizar: `/v1/me` baja de 16 a seis consultas al agrupar los `set_config` LOCAL, y un lote de 12 valores pasa de 12 viajes a uno. Las pruebas verifican restablecimiento entre transacciones. No cambia autorización, modelo/prompts, puntuación ni calidad de voz.

## Arquitectura

Se conserva la dirección de dependencias de Clean Architecture: contratos/metadatos sin framework, servicio de lectura autorizado en application, repositorio SQL/decoradores de proveedor en infrastructure, transporte HTTP/WS en api/shared HTTP y composición en bootstrap. El dominio de simulación/voz sigue sin dependencias de FastAPI, SQLAlchemy, HTTPX o Redis. SRP separa captura, medidas, cola, persistencia, consulta y mantenimiento; ISP/DIP permiten sustituir observadores, tracker y repositorios por contratos pequeños. La revisión de imports de domain/application no encuentra dependencias a infraestructura/API/bootstrap.

La cola y las llamadas al proveedor no mantienen una transacción de negocio abierta. El resultado operativo nuevo de evaluación sólo comunica estado/intento/espera al worker; el resultado durable, las leases y las reglas comerciales permanecen en sus módulos existentes.

## Medición reproducible y límites

Cinco peticiones de perfil por pasada sobre PostgreSQL/Auth reales locales y proveedores fake. No son pruebas de carga ni permiten prometer un SLA.

| Medida | Antes | Después |
| --- | --- | --- |
| Consultas SQL de `/v1/me`, en cada una de cinco muestras | 16 | 6 |
| Consultas para 12 valores de contexto LOCAL | 12 | 1 |
| Mediana local de perfil | 79,17 ms | 63,90 ms |

Se optimiza sólo el contexto medido: 62,5 % menos consultas por perfil, sin índices/cachés especulativas de negocio. La prueba real verifica limpieza del contexto tras commit y al reutilizar conexión. Logs/mediciones locales ignorados por Git en `.cache/checkpoint23-performance-{before,after}.json`.

Advisors locales: cero ERROR y 171 WARN, con clasificación y alcance en [Observabilidad](../OBSERVABILITY.md#advisors-locales-y-trabajo-pendiente). No se ocultan esas recomendaciones ni se presentan como defectos reproducidos de autorización: 134 initplans RLS, 32 políticas permisivas y cinco search_path de guards previos. El catálogo confirma invoker, ausencia de CREATE en esquemas de negocio/public y ausencia de BYPASSRLS para los roles no privilegiados. Su revisión antes de producción queda explícita en el 25, midiendo planes/carga antes de optimizar políticas.

Telemetría best-effort, buffer acotado, pérdidas visibles y métricas del proceso actual; sin agregado global o garantía de facturación. Retención de metadatos separada, organización obligatoria, mínimo 30 días y dry-run por defecto; pruebas limitadas a datos de QA propios. Sin proveedor pagado, hosting, WebKit o pruebas físicas.

## Verificación

| Control | Resultado |
| --- | --- |
| `npm run check`, código final | PASS: lint/formato, mypy 317 fuentes, TypeScript, 420 backend, 62 frontend y cuatro tests del escáner; build PWA de 64 recursos / 905,78 KiB |
| Integración PostgreSQL/Auth/Redis/worker | Cobertura final de los 86 casos: pasada completa 85 PASS y un inventario heredado 33→34 corregido; los cuatro controles de infraestructura se repiten con PASS. Incluye ocho casos nuevos de observabilidad |
| Métricas de jobs, repetición final | PASS: 11 casos de observabilidad y prueba del worker real con imagen final. SOURCE_CONFLICT terminal se registra como failed, conservando el estado durable existente |
| Migraciones/modelos | Head 978759c72e9a y alembic check sin cambios; 34 tablas = 31 con FORCE RLS + tres catálogos RBAC de sólo lectura |
| Medición | Perfil 16→6 consultas y contexto 12→1; aislamiento LOCAL y referencias cruzadas verificados |
| Privacidad/operación | PASS: admin tenant, revocación, uso NULL/monedas, INSERT-only de worker, cola llena/DB caída, retención acotada y contexto concurrente |
| Secretos | PASS: 552 archivos e historial Git, cero hallazgos; sin dependencias nuevas ni cambios de locks |
| Regresión navegador | PASS: 22/22, Edge escritorio/Pixel 7; texto, voz, selección, benchmarks, biblioteca, shell, manifest y XSS |
| PWA compilada | PASS: 8/8, cuatro layouts Chromium/Edge; offline público, exclusión de API privada y actualización que conserva llamada/borrador |
| Advisors | Cero ERROR, 171 WARN clasificados; pendientes anteriores a producción explícitos, sin prometer rendimiento a escala |

La integración inicial detectó que ON CONFLICT(id) exigía lectura implícita al escritor; se usa ON CONFLICT DO NOTHING sin target, sin ampliar permisos. La retención dejó de usar SELECT FOR UPDATE para conservar la ausencia de UPDATE. Ambos fallos se reprodujeron y sus pruebas reales pasan. Se actualizan las expectativas de head/inventario y la prueba de ausencia de conexión durante proveedor verifica el pool propio, sin confundir actividad de otros procesos.

La revisión final reprodujo un error de etiquetado de jobs (SOURCE_CONFLICT se contaba como retry aunque la política ya terminaba el trabajo). La prueba nueva falló antes de corregirlo y pasa después. Sólo cambia el resultado operativo de telemetría; se repiten todos los controles generales y el worker real. La regresión E2E precede a esa corrección de etiqueta; la PWA usa el código final.

Las primeras ejecuciones de navegador quedaron inconclusas por interrupciones del host/revisión de permisos y una recarga durante diagnóstico. No se cuentan como PASS. Se sustituyen por la pasada completa de 22 casos sin cambios de código en ejecución. Logs locales en .cache/checkpoint23-*, ignorados por Git.

## QA del frontend

Recorrido: login → home y Cuenta; práctica de texto/voz → turno confirmado/evaluación; manager invita → candidato completa batería → comparación/revocación; biblioteca comparte/retira. Perfil con markup → saludo literal → Cuenta, sin ejecutar eventos. PWA: instalación → offline público → recuperación y actualización entre pestañas conservando llamada/borrador.

Entorno: http://127.0.0.1:5173 y PWA de producción http://127.0.0.1:4173. Browser plugin not available; Playwright existente con canal msedge. Escritorio 1365×900, Pixel 7 412×839, iPhone 13 390×664 e iPad Mini 768×1024, según los presets instalados. Todos emulados en Chromium. Sin dependencias de navegador nuevas; no es prueba de WebKit ni de dispositivos físicos.

| Comprobación | Evidencia |
| --- | --- |
| Identidad | PASS: rutas/títulos esperados, Pein · Inicio, instalación y fallback offline |
| Contenido visible | PASS: saludo, controles, llamada y estados públicos reales, sin pantalla vacía |
| Overlay | PASS: sin overlay Vite en los estados comprobados |
| Consola | PASS en XSS y actualización PWA con captura de errores; NO_COLOR/FORCE_COLOR es aviso del runner, no de la aplicación |
| Capturas | PASS: escritorio/móvil inspeccionados; markup literal, llamada y fallback sin desbordamiento horizontal |
| Interacción | PASS: login/Cuenta, texto/voz, selección, biblioteca/benchmarks y recuperación/actualización PWA |

Capturas fuera de Git: C:/Users/<usuario>/AppData/Local/Temp/pein-checkpoint23-final-20261019/ y C:/Users/<usuario>/AppData/Local/Temp/pein-checkpoint23-pwa-final-20261019/. Los nombres checkpoint-13/16/19/20/21/22 identifican suites reutilizadas; las carpetas y la fecha corresponden a esta ejecución del 23. Se inspeccionan XSS escritorio/móvil, llamada de escritorio y llamada/offline PWA móvil.

Comandos principales: npm run check; npm run test:integration; npm run db:check; npm run security:scan; npm run telemetry:prune -- --help; test:e2e con security-boundaries, benchmarks, text-simulation, voice-simulation, hiring, learning-library y shell-pwa; npm run test:pwa --workspace frontend con build final previo. Proveedores fake; ningún consumo pagado ni envío a usuarios reales.

## Validación manual

- [ ] Login, organización, práctica de texto/voz y evaluación conservan su comportamiento.
- [ ] OrganizationAdmin puede consultar historial/uso de su organización; otras empresas, Candidate y personal sin `audit.read` no acceden.
- [ ] Coste/tokens desconocidos siguen nulos y no se suman monedas distintas.
- [ ] Revocar membresía/permiso impide nuevas lecturas; métricas de proceso sólo disponibles con `platform.support` actual.
- [ ] Logs de consulta y errores contienen códigos/correlación, sin SQL, parámetros, prompts, cuerpos, audio o credenciales.
- [ ] Revisar operación del buffer, retención y límites documentados antes de planificar producción.

## Inventario

24 archivos creados y 36 modificados respecto a `7261a54`. Sin dependencias nuevas ni cambios de lockfiles. Dos migraciones Alembic: `ff726b0aa334` y `978759c72e9a`; tabla `ai_runs`, integridad tenant de jobs y políticas de retención acotada. Capturas, logs y auxiliares fuera de Git.

### Creados

- `backend/app/bootstrap/telemetry_maintenance.py`
- `backend/app/observability/__init__.py`
- `backend/app/observability/api/__init__.py`
- `backend/app/observability/api/routes.py`
- `backend/app/observability/application/__init__.py`
- `backend/app/observability/application/history.py`
- `backend/app/observability/infrastructure/__init__.py`
- `backend/app/observability/infrastructure/history.py`
- `backend/app/observability/infrastructure/tables.py`
- `backend/app/observability/infrastructure/writer.py`
- `backend/app/shared/http/socket_telemetry.py`
- `backend/app/shared/telemetry/__init__.py`
- `backend/app/shared/telemetry/ai.py`
- `backend/app/shared/telemetry/context.py`
- `backend/app/shared/telemetry/errors.py`
- `backend/app/shared/telemetry/metrics.py`
- `backend/app/voice/infrastructure/telemetry.py`
- `backend/migrations/versions/978759c72e9a_add_bounded_telemetry_retention.py`
- `backend/migrations/versions/ff726b0aa334_add_tenant_scoped_ai_telemetry.py`
- `backend/tests/test_observability.py`
- `backend/tests/test_observability_integration.py`
- `docs/OBSERVABILITY.md`
- `docs/checkpoints/CHECKPOINT-23.md`
- `docs/decisions/ADR-017-private-telemetry-and-measured-query-budgets.md`

### Modificados

- `.env.example`
- `README.md`
- `backend/app/ai/infrastructure/compatible.py`
- `backend/app/ai/infrastructure/fake.py`
- `backend/app/bootstrap/ai.py`
- `backend/app/bootstrap/application.py`
- `backend/app/bootstrap/authentication.py`
- `backend/app/bootstrap/evaluation_work.py`
- `backend/app/bootstrap/infrastructure.py`
- `backend/app/bootstrap/logging.py`
- `backend/app/bootstrap/metadata.py`
- `backend/app/bootstrap/settings.py`
- `backend/app/bootstrap/speech.py`
- `backend/app/bootstrap/worker.py`
- `backend/app/evaluations/application/workflow.py`
- `backend/app/evaluations/infrastructure/tables.py`
- `backend/app/shared/http/request_context.py`
- `backend/app/shared/http/session.py`
- `backend/app/shared/persistence/context.py`
- `backend/app/shared/persistence/database.py`
- `backend/app/voice/api/routes.py`
- `backend/tests/test_local_infrastructure.py`
- `backend/tests/test_security_integration.py`
- `backend/tests/test_simulation_integration.py`
- `backend/tests/test_voice_integration.py`
- `docs/AI_ARCHITECTURE.md`
- `docs/ARCHITECTURE.md`
- `docs/DATABASE.md`
- `docs/DOMAIN.md`
- `docs/PROGRESS.md`
- `docs/ROADMAP.md`
- `docs/SECURITY.md`
- `frontend/src/shared/api/schema.d.ts`
- `infra/compose.yaml`
- `package.json`
- `scripts/tasks.mjs`

## Commit propuesto

```text
feat(observability): add application and AI telemetry
```

Xavier aprueba verificar, cerrar y hacer el commit del 23 e iniciar el 24 el 2026-10-20. Se comprueba la huella exacta de la entrega validada, sin cambios de código, y se repiten sus 11 pruebas de observabilidad: PASS. Los límites de proveedores, carga, advisors y dispositivos físicos siguen explícitos; esta aprobación no inventa pruebas manuales o físicas.

CHECKPOINT 23 CERRADO — Checkpoint 24 autorizado.
