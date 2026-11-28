# Checkpoint 8 — Simulación de texto end-to-end

Fecha de cierre técnico: 2026-09-26. Validación manual completada y checkpoint aprobado por Xavier el 2026-10-03, con autorización expresa para crear el commit y comenzar el Checkpoint 9.

Commit creado: `324a776 feat(simulation): add real-time text simulation experience`. Los límites siguientes describen la entrega del 8; la integración de IA y las exclusiones del reloj se actualizan en [Checkpoint 9](CHECKPOINT-9.md).

## Alcance entregado

- Catálogo **Entrenamiento** con escenarios activos que tienen una versión publicada.
- Briefing de la versión más reciente con empresa, interlocutor, objetivo, información pública, dificultad y duración. No expone la persona privada ni el grafo de facts.
- Hipótesis de dolor obligatoria, guardada al iniciar una simulación sobre esa versión sellada.
- Llamada por texto a pantalla completa, responsive, con estado de conexión, transcript, entrada accesible y tiempo transcurrido.
- WebSocket autenticado con el token en el primer mensaje, control de Origin, timeout de autenticación y transacción independiente por comando.
- Envío de turnos con UUID y revisión esperada; el backend reutiliza el contrato de idempotencia y compare-and-swap del Checkpoint 7. La UI evita un segundo envío mientras espera la confirmación.
- Reconexión automática y recuperación por REST de turnos ya confirmados al regresar a la llamada. Un turno pendiente conserva su UUID: si la revisión sigue intacta se reenvía, y si ya avanzó se toma el estado persistido.
- Cierre manual idempotente con resultado `INCOMPLETE` y transcript conservado.
- Vencimiento con reloj del servidor: cierre automático de llamada silenciosa mientras el WebSocket está conectado, y comprobación al recuperar una llamada desconectada. El resultado es `LOST/TIME_EXPIRED`.
- Respuestas del `FakeLLMAdapter` sin acceso a un proveedor real.

## Contratos y flujo

Los recursos HTTP están bajo `/v1/organizations/{organization_id}`:

| Operación | Ruta | Resultado |
| --- | --- | --- |
| Listar prácticas | `GET /training` | Título, empresa, dificultad y versión publicada |
| Preparar práctica | `GET /training/{scenario_id}` | Brief público de la última versión |
| Iniciar llamada | `POST /simulations` | Sesión pública creada y revisión 1 |
| Recuperar llamada | `GET /simulations/{simulation_id}` | Sesión y turnos confirmados; aplica vencimiento pendiente |
| Finalizar llamada | `POST /simulations/{simulation_id}/end` | Resultado y transcript persistidos |

`/simulations/{simulation_id}/live` es el WebSocket. El navegador envía `{type: "authenticate", access_token}` al abrirlo y luego `{type: "turn", command_id, expected_revision, text}`. El servidor devuelve `ready` o `session` con la proyección pública; `ping` recibe `pong`; un comando inválido recibe `error`. El token no aparece en la URL. El backend vuelve a comprobar sesión, membresía y permisos en cada comando. Cada cierre o reconexión lee datos persistidos; no regenera el fake.

La proyección pública incluye ID, versión, estado, revisión, hipótesis propia, fechas, desenlace, brief y turnos. No serializa estado interno del prospecto, persona privada, facts ocultos, dependencias, objeciones, snapshots, eventos ni evidencias de evaluación. Las respuestas HTTP llevan `Cache-Control: no-store` y el service worker no cachea `/api`.

## Arquitectura

`SimulationEngine` decide el vencimiento y cierre como transiciones de dominio. `SimulationRunner` coordina autorización, auditoría, idempotencia, persistencia y replay mediante ports. `TrainingCatalog` crea la vista pública del escenario. `simulations/api` traduce esos casos de uso a HTTP y WebSocket, sin introducir SQL ni reglas de revelación en los controladores. El adaptador SQL sigue bajo infraestructura y `FakeLLMAdapter` implementa los ports de análisis y prospecto. Cada operación WebSocket obtiene su propia sesión transaccional; la conexión abierta no retiene conexiones PostgreSQL.

En React, `TrainingPage`, `BriefingPage` y `SimulationPage` separan las pantallas; `api.ts` y `realtime.ts` contienen los transportes. La ruta de llamada usa un marco propio para conservar espacio en móvil. Las claves de consulta incorporan usuario, organización y recurso. [ARCHITECTURE](../ARCHITECTURE.md#aplicación-de-clean-architecture-y-solid-en-el-checkpoint-8) registra la evidencia de Clean Architecture y SOLID.

## Verificaciones ejecutadas

| Comando o revisión | Resultado |
| --- | --- |
| Pruebas específicas de motor/aplicación | PASS: 19 casos, incluido vencimiento de llamada inactiva y auditoría única |
| `npm run check` | PASS: Ruff, ESLint, formato, mypy, TypeScript, 105 pruebas backend ordinarias, 13 frontend y build PWA |
| `npm run test:integration` | PASS: 22 pruebas contra PostgreSQL, Supabase Auth, Redis y Storage locales |
| `npm run test:e2e` | PASS: 20 flujos Playwright, 10 en escritorio y 10 en Pixel 7 emulado |
| `npm run db:check` | PASS: ninguna operación Alembic pendiente |
| `npm run infra:verify` | PASS: persistencia tras recrear contenedores, 22 integraciones y round trip del worker |
| Revisión visual | Briefing y llamada inspeccionados en 1365×900 y Pixel 7; transcript, cabecera y entrada visibles |

La suite del checkpoint publica un escenario, consulta el briefing, inicia una llamada, envía un turno por WebSocket, abandona y recupera la pantalla, finaliza y comprueba el transcript sin errores de navegador. Las pruebas de motor verifican timeout, pérdida, idempotencia y filtrado factual. La integración REST comprueba que briefing y sesión omiten persona, facts y objeciones privados; PostgreSQL también conserva el cierre por vencimiento de una llamada sin turnos y lo devuelve sin duplicar eventos.

## Inventario de archivos

Modificados: `README.md`; `backend/app/bootstrap/application.py`, `authentication.py`; `backend/app/shared/http/session.py`; `backend/app/simulations/application/ports.py`, `service.py`; `backend/app/simulations/domain/engine.py`, `models.py`; `backend/app/simulations/infrastructure/fake_llm.py`, `repository.py`; `backend/pyproject.toml`, `uv.lock`; `backend/tests/test_simulation_application.py`, `test_simulation_engine.py`, `test_simulation_integration.py`; `frontend/e2e/local-auth.ts`, `shell-pwa.spec.ts`; `frontend/src/app/App.tsx`, `router.tsx`; `frontend/src/shared/api/schema.d.ts`, `frontend/src/shared/styles/base.css`; `frontend/vite.config.ts`; `docs/AI_ARCHITECTURE.md`, `ARCHITECTURE.md`, `DOMAIN.md`, `PROGRESS.md`, `ROADMAP.md`, `SECURITY.md`.

Creados: `backend/app/simulations/api/__init__.py`, `routes.py`, `schemas.py`; `backend/app/simulations/application/training.py`; `frontend/e2e/text-simulation.spec.ts`; `frontend/src/app/RootFrame.tsx`; `frontend/src/features/simulations/BriefingPage.tsx`, `SimulationPage.tsx`, `TrainingPage.tsx`, `api.ts`, `realtime.ts`, `types.ts`; este documento. No hay migración de base de datos nueva.

## Validación manual

1. Iniciar Docker Desktop y, desde la raíz, ejecutar `npm run dev:infra`, `npm run seed:local` y `npm run dev`. Abrir [Pein local](http://127.0.0.1:5173). Las credenciales de prueba están en `.cache/demo-accounts.json`, excluido de Git.
2. Entrar como `OrganizationAdmin` o `SalesManager`, elegir una organización, crear un escenario en **Escenarios** y publicar su versión. Comprobar que aparece en **Entrenamiento**; un borrador sin publicar y un escenario archivado no deben aparecer.
3. Abrir **Preparar llamada**. Comprobar empresa, interlocutor y contexto público. La hipótesis vacía debe impedir el inicio; escribir una hipótesis e iniciar.
4. Enviar una pregunta, por ejemplo «¿Cómo gestionáis hoy este proceso?». Comprobar el estado **Conectado**, el avance del reloj y un turno propio seguido de una respuesta del prospecto. Probar `Enter` y `Shift+Enter`.
5. Retroceder al briefing y volver con el botón del navegador. La conexión debe recuperarse y el turno confirmado debe seguir una sola vez. Confirmar que el transcript no muestra estado interno ni facts privados.
6. Pulsar **Finalizar llamada**, aceptar la confirmación y comprobar que muestra **Práctica finalizada**, desactiva la entrada y conserva el transcript. Volver a **Entrenamiento**.
7. Repetir los pasos principales con ventana móvil. La cabecera, transcript, entrada inferior y botones deben permanecer accesibles sin desbordamiento horizontal.
8. Opcional para un escenario con límite de 3 minutos: dejar la llamada abierta sin enviar un turno hasta que venza. Debe cerrar con resultado de tiempo agotado. La prueba automatizada comprueba exactamente el deadline sin esperar tres minutos.

Comandos de revisión técnica:

```powershell
npm run check
npm run db:check
npm run test:integration
npm run test:e2e
```

## Límites conocidos

- Las respuestas proceden del fake. Proveedor LLM y analizador semántico se añaden en los Checkpoints 9 y 10.
- El reloj es tiempo de pared del servidor. La política de exclusión de latencia de proveedor, pausa del coach y fallos técnicos se completará al incorporar esas capacidades.
- Una llamada abandonada sin WebSocket abierto se marca vencida al recuperarla. No existe aún un job global que cierre llamadas abandonadas en segundo plano.
- Se usa el bearer en el primer mensaje WebSocket. Un ticket corto de un solo uso y los límites de conexiones por identidad/organización siguen pendientes de endurecimiento antes de producción; [SECURITY](../SECURITY.md) los registra.
- El resultado final aún no contiene score ni informe de evaluación; corresponden a los Checkpoints 12-13.
- La sesión Auth se guarda solo en memoria. Tras recargar, el usuario debe entrar otra vez y abrir la URL de la llamada para recuperar sus turnos.

## Commit autorizado

```text
feat(simulation): add real-time text simulation experience
```
