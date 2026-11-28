# Checkpoint 12 — Evaluation Engine

Fecha: 2026-10-08. Checkpoint 11 validado por Xavier y confirmado en `3752f94`. Checkpoint 12 validado y aprobado por Xavier; commit `7d5b2d6` (`feat(evaluation): implement evidence-based SPIN scoring engine`). Inicio del Checkpoint 13 autorizado.

## Entrega y decisiones

Motor puro de evaluación, métricas deterministas y scoring SPIN ponderado. Créditos por procedencia: pregunta=1, ofrecido=0,25; mayor evidencia una vez por fact. Público, ruido y NEVER no aportan ni denominador. SPIN sin peso queda nulo. Overall: extracción 60 %, reunión 25 %, pain 15 %; coeficientes iniciales, sin calibración empírica. Reunión confirmada cualificada=100, sin cualificar=40, resto=0. Pain prospecto=100, ambiguo=25, SDR/ausente=0.

Resultado: facts/procedencia/pain speaker, oportunidades disponibles frente a bloqueadas, peso/condición/enfoque, reunión, pérdida y turno exacto del punto de no retorno. Ratio de palabras Unicode, preguntas, ruido, tiempos y condición asistida. Solo ruta efectiva puntúa; coach/práctica descartados se separan. Ruido se imputa al turno completo, sin medir duración de habla.

Semántica separada con siete criterios: Opening, Question Quality, Reformulation, Depth, Listening, Objection Handling y Pain Formulation. Grado controlado 25/65/100, explicación, confianza y citas exactas. Mínimo 80 y evidencia del SDR; escucha/reformulación requieren prospecto seguido por respuesta SDR. Evidencia insuficiente queda rechazada sin score; esquema/cita inexistente falla el intento. No altera Overall, SPIN o desenlace. Fake sin guion: `FAKE_NOT_ASSESSED`, sin notas positivas inventadas.

Jobs SQL durables distribuidos por Dramatiq/Redis, sin BackgroundTasks. POST confirma solicitud en PostgreSQL; scanner publica UUID cada cinco segundos. Lease 90 segundos, máximo tres intentos, backoff y resultado único; caducidad recupera crashes, token evita confirmación tardía. No hay transacción SQL abierta durante el proveedor. Rol `pein_worker` separado, sin BYPASSRLS, Auth, DELETE o modificación de simulaciones. Metadatos globales limitados por columnas; fuentes requieren reserva viva y RLS.

Una fila `evaluation_jobs` integra trabajo y resultado JSONB tipado en lugar de las cuatro tablas inicialmente previstas. No se duplica información sin consultas que lo requieran. Solicitud posterior al cierre y coach resuelto evita evaluar una pérdida que aún admite rewind. Detalle de esta adaptación: [ADR-007](../decisions/ADR-007-evaluation-rubric-and-durable-jobs.md), [ADR-004](../decisions/ADR-004-redis-jobs.md). Clean Architecture/SOLID: [ARCHITECTURE](../ARCHITECTURE.md#aplicación-de-clean-architecture-y-solid-en-el-checkpoint-12).

## API y operación

`POST /v1/organizations/{organization_id}/simulations/{simulation_id}/evaluation`: HTTP 202, destino final único y solicitud idempotente. `GET` consulta estado/resultado o nulo si aún no se solicitó. Solo participante autorizado; Candidate, otro SDR y otra empresa no acceden. No publica tokens de reserva ni error privado.

Estados PENDING, RUNNING, COMPLETED, FAILED. FAILED tras tres intentos es terminal; repetir POST consulta ese trabajo sin borrarlo ni reiniciar su contador. Resultado terminal inmutable. Semántica puede quedar NO_TRANSCRIPT, NO_EVIDENCE, PARTIAL, FAKE_NOT_ASSESSED o SKIPPED_INPUT_LIMIT; métricas deterministas permanecen explícitas. Sin truncamiento silencioso: más de 100 turnos o 55.000 caracteres de payload omiten semántica.

Migraciones incrementales `5018aa44f882` y `e43f1fc6dbb6`, head `e43f1fc6dbb6`, 27 tablas privadas. La segunda restringe la lectura inicial del worker a columnas de metadatos, sin reescribir SQL ya aplicado. `dev:infra` amplía credencial worker en instalaciones existentes sin regenerar las anteriores, provisiona rol y reconstruye imagen. Configurar proveedor API y worker expresamente si se cambia a compatible; localhost del contenedor es el propio contenedor.

## Verificación

| Comprobación | Resultado |
| --- | --- |
| npm run check | PASS: lint/formato, mypy 187 fuentes, TypeScript, 265 pruebas backend ordinarias, 13 frontend y build PWA |
| Dominio y semántica nuevos | 32 casos de pesos, N/A, procedencia, máximo crédito, rama, ruido, cita, grados, pareja causal y límites |
| npm run test:integration | PASS: 43 pruebas reales, siete nuevas de evaluación/worker |
| Redis/Dramatiq real | PASS: scanner entrega, resultado COMPLETED, intento único y POST repetido conserva resultado |
| db:migrate / db:check | PASS: revisiones aplicadas y sin operaciones pendientes |
| api:types | PASS: contrato generado |
| npm run test:e2e | PASS: 28 flujos, 14 escritorio y 14 Pixel 7 |
| Proveedor real / despliegue | No ejecutados; suites fake |

La primera integración corrigió un fixture de cierre sin expected_revision; las pruebas de dominio corrigieron aserciones de palabras y selección de fact ordenado. Se verificaron privilegios del worker, acceso antes/después de reserva, token vencido, propietario tardío, tres crashes/fallos, otra organización/SDR/Candidate y ausencia de resultado falso. Las fuentes semánticas excluyen datos no revelados y ramas descartadas.

El resultado JSON y contratos son nuevos; no se ha añadido UI post-call del 13. La QA de regresión usa Playwright del proyecto con Edge y Pixel 7 emulado; no se atribuye a dispositivos físicos o PWA de producción. La primera ejecución no emitió un resultado completo; se repitió aisladamente y terminó 28/28. El worker se reconstruyó con el código final y su entrega Redis se repitió, PASS. La existencia de citas válidas no certifica la interpretación de un modelo real.

## Validación manual

Desde PowerShell en la raíz, con Docker Desktop activo:

```powershell
npm run dev:infra
npm run db:migrate
$env:PEIN_LLM_PROVIDER = 'fake'
npm run dev
```

1. Abrir [Pein local](http://127.0.0.1:5173). Si faltan cuentas, ejecutar `npm run seed:local` con la API activa y usar las credenciales privadas de `.cache/demo-accounts.json`.
2. Publicar un escenario con pesos SPIN y practicar como su participante. Finalizar la llamada y resolver cualquier coach pendiente. Copiar organización y simulación de la URL `/simulation/UUID_ORGANIZACION/UUID_LLAMADA` (usar sus UUID reales).
3. En otra terminal ejecutar:

```powershell
npm run evaluation:demo -- --organization-id UUID_ORGANIZACION --simulation-id UUID_LLAMADA
```

4. Introducir email del participante y contraseña oculta. Esperar COMPLETED. Abrir `.cache/evaluation-UUID_LLAMADA.json`. No versionar ni compartir ese resultado privado.
5. Revisar Overall, SPIN y denominadores, pesos descubiertos/ofrecidos, hechos excluidos, pain speaker, desenlace y Meeting Quality. Una capa sin hechos puntuables queda nula. El ratio identifica TEXT_WORDS_APPROXIMATION.
6. Verificar oportunidades: descripción/peso/enfoque y disponibilidad histórica diferenciada de condiciones pendientes. Nada de esto debe aparecer durante la llamada.
7. Verificar fake con FAKE_NOT_ASSESSED y dimensiones semánticas nulas. No presentar esas dimensiones como evaluación real. Repetir el comando: mismo ID, resultado e intentos.
8. Probar el comando sobre llamada abierta o coach pendiente: debe rechazarla. Con otro SDR/Candidate o tenant: acceso denegado, sin resultado privado.
9. Probar una práctica asistida con rewind y otra OFF. Revisar assisted, rewind_count, practice_seconds, intervenciones vigentes/descartadas; el score/citas no usan turnos descartados.
10. Revisar una pérdida: causa/desenlace y punto de no retorno cuando exista, referenciado al turno correcto. Una reunión no cualificada tiene menos crédito que una cualificada.
11. Para probar recuperación sin borrar datos, detener solo el worker, solicitar un trabajo por el comando y comprobar que sigue pendiente; arrancar el worker y repetir para obtener su resultado. Los siguientes comandos actúan únicamente sobre ese contenedor local:

```powershell
docker stop pein-local-worker-1
# Solicitar una evaluación de otra llamada finalizada; queda PENDING.
docker start pein-local-worker-1
# Repetir evaluation:demo: debe recuperar el mismo trabajo.
```

12. Confirmar que la UI de llamada sigue funcionando en escritorio/móvil y que todavía no se anticipa el informe completo del 13. Semántica con grados/citas sintéticos, fallos, token tardío y concurrencia se verifican automáticamente.

Comprobaciones reproducibles; detener dev antes de E2E, que inicia su API:

```powershell
npm run check
npm run test:integration
npm run db:check
$env:PEIN_E2E_CHANNEL = 'msedge'
npm run test:e2e
```

No se ha probado caída física de Redis, recalibración con modelos reales, reproceso administrativo, backups/retención de producción ni doble facturación externa. Observabilidad durable, límites globales y rendimiento quedan para el 23; guía completa en el 25.

## Inventario exacto

27 archivos nuevos:

```text
backend/app/bootstrap/evaluation_demo.py
backend/app/bootstrap/evaluation_work.py
backend/app/evaluations/__init__.py
backend/app/evaluations/api/__init__.py
backend/app/evaluations/api/routes.py
backend/app/evaluations/application/__init__.py
backend/app/evaluations/application/ports.py
backend/app/evaluations/application/semantic.py
backend/app/evaluations/application/service.py
backend/app/evaluations/application/workflow.py
backend/app/evaluations/domain/__init__.py
backend/app/evaluations/domain/models.py
backend/app/evaluations/domain/opportunities.py
backend/app/evaluations/domain/scoring.py
backend/app/evaluations/infrastructure/__init__.py
backend/app/evaluations/infrastructure/repository.py
backend/app/evaluations/infrastructure/tables.py
backend/app/shared/jobs/dispatch_pulse.py
backend/app/shared/jobs/ports.py
backend/app/shared/jobs/redis_queue.py
backend/migrations/versions/5018aa44f882_add_durable_evidence_based_evaluations.py
backend/migrations/versions/e43f1fc6dbb6_limit_evaluator_job_reads_to_metadata.py
backend/tests/test_evaluation_domain.py
backend/tests/test_evaluation_integration.py
backend/tests/test_evaluation_semantic.py
docs/checkpoints/CHECKPOINT-12.md
docs/decisions/ADR-007-evaluation-rubric-and-durable-jobs.md
```

29 archivos modificados:

```text
README.md
backend/app/ai/application/contracts.py
backend/app/ai/infrastructure/fake.py
backend/app/bootstrap/ai.py
backend/app/bootstrap/application.py
backend/app/bootstrap/authentication.py
backend/app/bootstrap/metadata.py
backend/app/bootstrap/provision_local.py
backend/app/bootstrap/settings.py
backend/app/bootstrap/worker.py
backend/app/shared/http/session.py
backend/app/simulations/domain/conversation_rules.py
backend/tests/test_local_infrastructure.py
docs/AI_ARCHITECTURE.md
docs/ARCHITECTURE.md
docs/DATABASE.md
docs/DOMAIN.md
docs/PROGRESS.md
docs/ROADMAP.md
docs/SECURITY.md
docs/checkpoints/CHECKPOINT-11.md
docs/decisions/ADR-004-redis-jobs.md
frontend/src/shared/api/schema.d.ts
infra/README.md
infra/compose.yaml
infra/worker.Dockerfile
package.json
scripts/infra.mjs
scripts/tasks.mjs
```

Total: 56 archivos. Sin dependencias ni lockfiles nuevos. Cachés, logs, build, credenciales y resultados privados quedan fuera de Git.

## Commit propuesto, sin ejecutar

```text
feat(evaluation): implement evidence-based SPIN scoring engine
```

CHECKPOINT 12 COMPLETADO — esperando validación manual.
