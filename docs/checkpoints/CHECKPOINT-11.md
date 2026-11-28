# Checkpoint 11 — Coach

Fecha de cierre técnico: 2026-10-03. Checkpoint 10 aprobado y confirmado en `9a1c6ac`. Xavier validó y aprobó el Checkpoint 11 el 2026-10-08, autorizando su commit y el inicio del 12. Confirmado en `3752f94` (`feat(coaching): add explainable coach interventions and rewind`).

## Alcance entregado

- Elección inicial Coach ON/OFF y cambio durante la llamada, registrados en auditoría.
- Ocho triggers deterministas prioritarios con versión, turno causal, cita propia, explicación y recomendación breve.
- Pausa persistente que excluye el tiempo de reflexión del reloj del escenario.
- Continuar, desactivar o reintentar el último turno; no se ofrece una pregunta prefabricada.
- Rewind completo desde el snapshot autorizado, padre descartado conservado, snapshot final archivado y nueva rama con prefijo heredado.
- Transcript/contextos de agentes sobre el linaje efectivo; replay privado con toda la auditoría.
- Persistencia atómica, idempotencia concurrente, bloqueo de reserva activa, RLS y FK/guard de linaje.
- UI responsive y contrato generado. Sin dependencias nuevas, proveedor real ni despliegue.

Evaluación, scoring, informe y exploración de ramas quedan para el 12-13. Biblioteca de momentos en el 19; contabilidad durable de consumo IA en el 23; guía completa de instalación/uso/admin en el 25.

## Decisiones y límites

| Tema | Comportamiento |
| --- | --- |
| Modo inicial | OFF; el participante lo activa en briefing o durante la llamada. `SimulationStarted` conserva su elección. |
| Orden de triggers | Afirmación no contrastada, pain atribuido por el SDR, pitch prematuro, reunión prematura, racha cerrada, ausencia de pregunta, monólogo y caída de interés. Una intervención por turno. |
| Pitch/reunión | Prematuros si el estado previo todavía no tiene pain expresado por el prospecto. La respuesta posterior no justifica retroactivamente la propuesta. |
| Umbrales v1 | Tres o más preguntas cerradas; tres o más turnos sin pregunta; monólogo marcado por analizador desde 120 palabras; interés cae al menos 15 puntos. |
| Afirmación | Expresiones categóricas como «Te confirmo que…» sobre un tema del escenario no conocido, sin pregunta/cita/hipótesis/fuente reconocida. Falta de contraste, sin certificar falsedad. Regla conservadora con riesgo de falsos positivos/negativos. |
| Explicación | Texto controlado sin facts, pesos, deltas o soluciones privadas. La cita reproduce hasta 400 caracteres del propio turno. |
| Pausa | `PAUSED_COACH` en llamada abierta; persiste al navegar/desconectar. Solo una acción autorizada la resuelve. |
| Pérdida | Conserva `ENDED`, desenlace, punto de pérdida y rama cerrada con intervención pendiente. Continuar mantiene la pérdida. El timeout del escenario no habilita intervención. |
| Rewind | Solo snapshot previo del último turno de la intervención pendiente. No permite seleccionar arbitrariamente una fecha o snapshot mediante API. |
| Restauración | Métricas, hechos/procedencia, elegibilidad, objeciones, errores, pain speaker, contadores, tiempo activo confirmado, terminalidad y point of no return. Semilla/escenario/motor/hipótesis permanecen fijos. |
| Orden | Revisión y secuencia global crecen; el índice de conversación vuelve al prefijo. Las filas previas no se copian ni eliminan funcionalmente. |
| Práctica | `practice_seconds` suma tiempo activo imputado a turnos SDR confirmados de todas las ramas; `rewind_count` nunca retrocede. No equivale a todo el tiempo de pared ni duración de habla. |
| Coste | Los logs existentes se conservan; no se inventa coste cero ni se anticipa `ai_runs` del 23. |
| Concurrencia | UUID/hash y revisión; bajo bloqueo no se actúa con reserva de proveedor activa. Repetir idénticamente devuelve recibo sin otra rama; contenido distinto produce conflicto. |

La nueva rama hereda el prefijo por posiciones de turno/evento del snapshot; añade su propio sufijo. Turnos, discoveries y evidencia de sufijos descartados no llegan al transcript o contexto de IA vigente. El replay conserva todas las filas y un snapshot final del intento descartado. Si el snapshot era anterior al punto de pérdida, la hija puede evitarlo; si ya lo contenía, lo conserva. No se elimina el punto original de la auditoría.

La evidencia de Clean Architecture y SOLID está en [ARCHITECTURE](../ARCHITECTURE.md#aplicación-de-clean-architecture-y-solid-en-el-checkpoint-11). `CoachPolicyPort` desacopla la orquestación; `CoachingRepository` segrega operaciones; bootstrap inyecta política y SQL. [ADR-006](../decisions/ADR-006-coach-pause-and-practice-time.md) explica reloj y acumulación; [ADR-005](../decisions/ADR-005-sealed-scenarios-and-rewind.md), el linaje.

## Persistencia y API

Migraciones `fb24424bd0a2` y `bf23dbbd27af`, head final `bf23dbbd27af`; veintiséis tablas privadas. Nuevas `coach_interventions` y `coaching_commands`, con RLS activada/forzada y sin privilegios de Data API. El runtime solo puede resolver fecha/estado de una intervención pendiente, sin editar cita/explicación ni borrar recibos. Linaje y snapshot tienen FK compuestas; el guard exige padre descartado y posiciones exactas.

La segunda migración corrige referencias `RESTRICT` que impedían limpiar llamadas completas de pruebas: usa comprobaciones `NO ACTION` diferidas al commit, manteniendo integridad y privilegios. Se verificó la limpieza del conjunto con ramas anidadas; no hay API de borrado ni política de retención de producción nueva.

`POST /v1/organizations/{organization_id}/simulations/{simulation_id}/coach` recibe `command_id`, `expected_revision`, `action`, `intervention_id` y `mode`. Acciones: `CONTINUE`, `REWIND` y `MODE`. Todos los recursos y permisos se comprueban de nuevo. Campos extra, incluido un `snapshot_id` aportado por cliente, se rechazan. REST/WS publican modo, pausa, intervención segura, rama vigente y contadores; no estado interno ni snapshots.

## Verificación técnica

| Comprobación | Resultado |
| --- | --- |
| `npm run check` | PASS: lint/formato, mypy de 162 archivos, TypeScript, 233 tests backend ordinarios, 13 frontend y build PWA |
| Dominio del coach | 41 casos: triggers, afirmaciones/citas/hipótesis, restauración completa, pausas prolongadas, terminalidad y linaje |
| `npm run test:integration` | PASS: 36 pruebas reales; diez de coach, incluida afirmación natural sin tags internos |
| `npm run db:migrate` | PASS: las dos revisiones aplicadas localmente |
| `npm run db:check` | PASS: sin operaciones pendientes |
| `npm run api:types` | PASS: contrato generado |
| `npm run test:e2e` | PASS: 28 flujos, 14 escritorio y 14 Pixel 7; ocho del coach repetidos después de corregir cabecera/contraste, todos PASS |
| Proveedor real | No ejecutado; pruebas con fake |

La primera integración detectó un problema de limpieza por `RESTRICT`, corregido con la segunda migración y comprobado con llamadas completas. Se actualizaron las aserciones de revisión/tabla de infraestructura. Playwright detectó título vacío y confirmación visual tardía del checkbox; se corrigieron el título como string único y un estado local del modo solicitado. Tras inspeccionar capturas se corrigieron el contraste de hover y la sexta columna de cabecera; las ocho pruebas del coach se repitieron con contraste mínimo 4,5:1 para los tres botones. La afirmación natural se prueba sin control tags.

Dos casos de integración se repitieron tras corregir el reloj terminal: continuar/reintentar una pérdida después de cinco minutos de reflexión, PASS. La llamada cerrada conserva su instante final; resolver el coach no resta ese tiempo otra vez. La suite ordinaria y build se ejecutaron de nuevo tras esta corrección.

El navegador integrado de Codex no pudo iniciar su kernel interno (`MODULE_NOT_FOUND`). La QA utiliza Playwright del proyecto, Edge local y viewport Pixel 7 emulado. Se inspeccionaron cuatro capturas de pausa/reintento en `%TEMP%/pein-checkpoint11-visuals`, fuera del repositorio. Explicación y transcript son legibles, los tres botones accesibles y la cabecera no se solapa. Las nuevas pruebas comprueban identidad de página, ausencia de overlay/error de consola, ancho y acciones. No se atribuye esta evidencia a dispositivos físicos, instalación PWA de producción o precisión de un modelo real.

## Validación manual

Desde PowerShell, en la raíz y con Docker iniciado:

```powershell
npm run dev:infra
npm run db:migrate
$env:PEIN_LLM_PROVIDER = 'fake'
npm run dev
```

Abrir [Pein local](http://127.0.0.1:5173). Si necesitas cuentas demo, ejecutar `npm run seed:local` en otra terminal con API activa. Usar las credenciales de `.cache/demo-accounts.json`, sin copiarlas a Git. La sesión está en memoria: si recargas deberás iniciar sesión y volver a la URL de la llamada.

1. Con OrganizationAdmin/SalesManager, publicar un escenario de prueba; con SDR, abrir Entrenamiento y preparar una llamada. Verificar que el coach está desactivado por defecto, marcarlo y aportar una hipótesis.
2. Enviar **«Te ofrezco nuestra solución.»** antes de descubrir pain. Debe aparecer «Un momento para pensar», tu cita, explicación y recomendación, sin una pregunta perfecta ni datos privados. La entrada no admite otro turno durante la pausa.
3. Esperar unos segundos: el timer permanece congelado. Ir atrás y adelante: la intervención y transcript confirmado deben recuperarse.
4. Pulsar **Reintentar desde el último turno**. Si era el primer turno, el transcript vigente vuelve a quedar vacío. Tu texto permanece en el editor; editarlo y enviar una pregunta propia. Debe continuar con coach ON.
5. En otra práctica provocar el mismo error y pulsar **Continuar con este intento**. El transcript conserva ese turno y respuesta; no crea otra rama ni revierte sus consecuencias.
6. Repetir con **Desactivar coach y continuar**. El checkbox indica OFF; nuevas propuestas prematuras no deben abrir un panel.
7. Cambiar Coach ON/OFF durante una llamada abierta, sin turno pendiente. El cambio se muestra mientras espera, queda confirmado y no altera el transcript. No debe poder cambiarse durante generación.
8. Con ON, encadenar **«¿Usáis correo?»**, **«¿Tenéis equipo interno?»**, **«¿Trabajáis con proveedores?»**. En un escenario sin otra condición previa, la tercera pregunta abre la explicación de racha cerrada.
9. Probar **«Vuestro problema es que os cuesta captar clientes.»** antes de que el prospecto exprese pain. En otra llamada, usar **«Te confirmo que tenéis…»** con un tema aún no contrastado del escenario. Una hipótesis explícita o cita no debe tratarse como afirmación categórica.
10. Si un turno acaba en pérdida con intervención pendiente, continuar conserva la pérdida. Reintentar puede volver al snapshot anterior; las pruebas automáticas comprueban que el original y su punto de pérdida siguen en auditoría. La exploración visual llegará en el informe.
11. Repetir pausa/reintento en una anchura móvil: explicación legible, panel desplazable, tres acciones accesibles y sin desbordamiento horizontal. Revisar teclado y foco visible.
12. Confirmar que el modo de prueba sigue visible, que el cierre conserva el transcript vigente y que no hay evaluación/informe todavía. Candidate y otro SDR no pueden abrir o actuar sobre esa llamada por su URL.

Para reproducir las comprobaciones automáticas, detener `dev` antes de Playwright, que arranca su propia API fake:

```powershell
npm run check
npm run test:integration
npm run db:check
$env:PEIN_E2E_CHANNEL = 'msedge' # Edge instalado; omitir si usas Chromium de Playwright
npm run test:e2e
```

La restauración de todos los campos, pérdida/punto previo, ramas anidadas, idempotencia concurrente, reserva/RLS y ausencia de facts descartados en contexto se comprueban automáticamente; la UI de informe aún no los visualiza.

## Inventario exacto

Veinte archivos nuevos:

```text
backend/app/coaching/__init__.py
backend/app/coaching/application/__init__.py
backend/app/coaching/application/ports.py
backend/app/coaching/application/service.py
backend/app/coaching/domain/__init__.py
backend/app/coaching/domain/claims.py
backend/app/coaching/domain/engine.py
backend/app/coaching/domain/models.py
backend/app/coaching/infrastructure/__init__.py
backend/app/coaching/infrastructure/serialization.py
backend/app/coaching/infrastructure/tables.py
backend/app/simulations/domain/lineage.py
backend/migrations/versions/bf23dbbd27af_defer_coaching_lineage_checks_for_.py
backend/migrations/versions/fb24424bd0a2_add_coaching_pauses_and_rewind_branches.py
backend/tests/test_coaching_domain.py
backend/tests/test_coaching_integration.py
docs/checkpoints/CHECKPOINT-11.md
docs/decisions/ADR-006-coach-pause-and-practice-time.md
frontend/e2e/coaching.spec.ts
frontend/src/features/simulations/CoachPanel.tsx
```

Veintiocho archivos modificados:

```text
README.md
backend/app/bootstrap/authentication.py
backend/app/bootstrap/metadata.py
backend/app/shared/http/session.py
backend/app/simulations/api/routes.py
backend/app/simulations/api/schemas.py
backend/app/simulations/application/ports.py
backend/app/simulations/application/service.py
backend/app/simulations/domain/engine.py
backend/app/simulations/domain/models.py
backend/app/simulations/infrastructure/repository.py
backend/app/simulations/infrastructure/serialization.py
backend/app/simulations/infrastructure/tables.py
backend/tests/test_local_infrastructure.py
docs/AI_ARCHITECTURE.md
docs/ARCHITECTURE.md
docs/DATABASE.md
docs/DOMAIN.md
docs/PROGRESS.md
docs/ROADMAP.md
docs/SECURITY.md
docs/checkpoints/CHECKPOINT-10.md
frontend/src/features/simulations/BriefingPage.tsx
frontend/src/features/simulations/SimulationPage.tsx
frontend/src/features/simulations/api.ts
frontend/src/features/simulations/types.ts
frontend/src/shared/api/schema.d.ts
frontend/src/shared/styles/base.css
```

Se registró el hash del commit aprobado del 10. Lockfiles y dependencias no cambian. Logs/cachés/build/capturas son artefactos temporales fuera del inventario versionado.

## Commit propuesto, sin ejecutar

```text
feat(coaching): add explainable coach interventions and rewind
```

CHECKPOINT 11 COMPLETADO — esperando validación manual.
