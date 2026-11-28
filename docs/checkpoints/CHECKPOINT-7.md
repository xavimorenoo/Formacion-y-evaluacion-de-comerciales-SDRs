# Checkpoint 7 — Motor de simulación determinista

Fecha de cierre técnico: 2026-09-18. Estado: implementación terminada; pendiente de validación manual de Xavier. No se ha creado el commit.

## Alcance entregado

- Inicio de una práctica propia sobre una versión sellada y un escenario activo.
- Rama raíz, estado interno, revisión, turnos, eventos y tiempo activo.
- Evaluación del lenguaje de condiciones ya sellado en el escenario.
- Ciclo `LOCKED -> ELIGIBLE -> REVEALED` con dependencias y política de divulgación.
- Evidencia separada para fact descubierto mediante pregunta y fact ofrecido por el prospecto.
- Cambios deterministas de interés, confianza, paciencia, irritación y engagement.
- Resistencia efectiva, información pública y umbral global de desbloqueo de la dificultad.
- Activación y resolución de objeciones.
- Solicitud, aceptación y rechazo de reunión.
- Reunión cualificada solo con problema e implicación descubiertos y pain verbalizado por el prospecto.
- Pérdida por timeout, cuelgue o point of no return; este último no se revierte dentro de la rama.
- Snapshot inicial y snapshot previo a cada comando, con hash canónico.
- Comandos idempotentes y conflicto si se reutiliza el ID con otro contenido.
- Replay persistido sin regenerar respuestas.
- Fake de analizador y prospecto sin red ni proveedor real.
- Persistencia PostgreSQL tenant, RLS, privilegios mínimos, FK compuestas, checks y auditoría.

No se han incorporado pantalla de llamada, endpoints de simulación, WebSocket, reconexión, proveedor LLM real, coach, rewind, evaluación ni informe.

## Flujo determinista

1. `SimulationRunner.start` autoriza `simulation.practice`, obtiene la membresía, exige una versión sellada y rechaza escenarios archivados.
2. `SimulationEngine.start` crea estado, rama, snapshot y eventos iniciales a partir de la versión, persona y dificultad.
3. `take_turn` calcula un hash de revisión y texto. Un comando ya confirmado devuelve el mismo recibo sin invocar de nuevo al fake.
4. El repositorio bloquea el intento y el motor valida estado, revisión y entrada.
5. El analizador devuelve `TurnObservation`; el motor aplica reglas, condiciones y dependencias, y construye `ProspectContext` con facts autorizados.
6. El prospecto devuelve `ProspectPlan`; el motor rechaza facts bloqueados o actos incoherentes antes de crear el turno.
7. Persistencia confirma en una transacción el comando, snapshot previo, turnos, eventos, facts y estado. Si termina, cierra la rama.
8. Replay ordena turnos, eventos, snapshots y evidencias ya confirmados; no vuelve a ejecutar agentes.

## Reglas verificadas

| Regla | Evidencia |
| --- | --- |
| Un fact bloqueado no llega al contexto ni puede revelarse | Test puro inspecciona el contexto y exige rechazo del plan |
| Una dependencia requiere procedencia correcta | El fact de implicación se desbloquea tras descubrir el problema en un turno anterior |
| Fact ofrecido no recibe crédito de discovery | Procedencia y turno de pregunta quedan diferenciados |
| Pain del SDR no cualifica la reunión | Mismo recorrido produce `MEETING_BOOKED` en vez de `QUALIFIED_MEETING_BOOKED` |
| Point of no return es irreversible | La recuperación posterior no elimina el punto y una aceptación tardía termina en pérdida |
| Timeout prevalece sobre el plan | Alcanzar el límite termina en `TIME_EXPIRED` |
| Cuelgue es terminal | Produce `LOST/HANG_UP` y bloquea turnos posteriores |
| Objeciones siguen condiciones selladas | Se registran `ObjectionTriggered` y `ObjectionResolved` |
| Reintento idéntico no duplica efectos | El recibo persistido se devuelve y el fake no se invoca otra vez |
| Replay es completo y ordenado | PostgreSQL devuelve seis turnos, eventos contiguos, snapshots y dos facts |

## Persistencia y seguridad

La revisión `d7e6f8a3c412`, posterior a `c2a7d4e91b63`, crea:

- `simulations`;
- `simulation_branches`;
- `simulation_commands`;
- `simulation_turns`;
- `simulation_events`;
- `simulation_state_snapshots`;
- `discovered_facts`.

Las tablas tienen RLS activada y forzada. `pein_runtime` recibe `SELECT`/`INSERT` y únicamente las columnas de `UPDATE` necesarias; no puede cambiar versión, participante, semilla, hipótesis o versión del motor. Los hijos exigen que la simulación padre pertenezca a la membresía participante del contexto. Otro miembro de la misma organización tampoco puede leer la llamada.

El esquema privado sigue fuera de Data API. `anon`, `authenticated` y `service_role` no tienen privilegios sobre estas tablas. Candidate carece de permisos de aplicación y de las banderas RLS. La prueba real cubre participante, otro SDR, Candidate y otra organización.

Las FK incluyen organización, simulación, rama, versión y turno donde corresponde. Un trigger diferido consulta el estado final para validar la rama activa al commit. La procedencia `DISCOVERED_BY_QUESTION` exige turno de pregunta y la evidencia referencia el fact de la misma versión sellada.

## Clean Architecture y SOLID

- `domain/models.py` define valores inmutables, enums y hashes.
- `domain/engine.py` contiene reglas puras y no importa infraestructura.
- `application/ports.py` separa analizador, prospecto y repositorio.
- `application/service.py` coordina autorización, idempotencia y auditoría.
- `infrastructure/fake_llm.py` implementa agentes deterministas sin red.
- `infrastructure/serialization.py`, `tables.py` y `repository.py` traducen PostgreSQL.
- Bootstrap compone el repositorio sin introducir SQLAlchemy en dominio o aplicación.

La evidencia por principio está en [ARCHITECTURE](../ARCHITECTURE.md#aplicación-de-clean-architecture-y-solid-en-el-checkpoint-7).

## Inventario exacto

Respecto a `461dbde`: 15 archivos modificados y 17 creados; 0 eliminados.

### Modificados

- `README.md`
- `backend/app/bootstrap/application.py`
- `backend/app/bootstrap/authentication.py`
- `backend/app/bootstrap/metadata.py`
- `backend/app/organizations/domain/roles.py`
- `backend/app/shared/http/session.py`
- `backend/tests/local_identity.py`
- `backend/tests/test_local_infrastructure.py`
- `docs/AI_ARCHITECTURE.md`
- `docs/ARCHITECTURE.md`
- `docs/DATABASE.md`
- `docs/DOMAIN.md`
- `docs/PROGRESS.md`
- `docs/ROADMAP.md`
- `docs/SECURITY.md`

### Creados

- `backend/app/simulations/__init__.py`
- `backend/app/simulations/application/__init__.py`
- `backend/app/simulations/application/ports.py`
- `backend/app/simulations/application/service.py`
- `backend/app/simulations/domain/__init__.py`
- `backend/app/simulations/domain/engine.py`
- `backend/app/simulations/domain/models.py`
- `backend/app/simulations/infrastructure/__init__.py`
- `backend/app/simulations/infrastructure/fake_llm.py`
- `backend/app/simulations/infrastructure/repository.py`
- `backend/app/simulations/infrastructure/serialization.py`
- `backend/app/simulations/infrastructure/tables.py`
- `backend/migrations/versions/d7e6f8a3c412_add_deterministic_simulation_engine.py`
- `backend/tests/test_simulation_application.py`
- `backend/tests/test_simulation_engine.py`
- `backend/tests/test_simulation_integration.py`
- `docs/checkpoints/CHECKPOINT-7.md`

## Verificación automatizada

| Comando | Resultado |
| --- | --- |
| Pruebas específicas | PASS: 15 pruebas de dominio/aplicación, llamada completa sin IA real |
| `npm run lint` | PASS |
| `npm run format:check` | PASS: 123 archivos Python y frontend |
| `npm run typecheck` | PASS: mypy estricto sobre 123 archivos y TypeScript |
| `npm run db:migrate` | PASS: `d7e6f8a3c412` aplicada |
| `npm run db:check` | PASS: ninguna operación Alembic pendiente |
| `npm run check` | PASS: lint, formato, tipos, 101 pruebas backend, 13 frontend y build PWA |
| `npm run test:integration` | PASS: 21 pruebas reales; 101 ordinarias excluidas |
| `npm run infra:verify` | PASS: recuperación y persistencia de PostgreSQL, Redis y Storage, 21 integraciones y round trip del worker |

La integración del checkpoint crea identidades y organizaciones reales, publica una versión, completa tres turnos con el fake, reintenta un comando, reconstruye el replay y comprueba RLS entre participantes y tenants. También fuerza una rama inconsistente y confirma que PostgreSQL rechaza el commit.

## Validación manual

Esta fase no tiene todavía una pantalla: el Checkpoint 8 expondrá el briefing, conversación y transcript. La validación manual del 7 revisa el motor y su ejecución reproducible.

1. Con Docker Desktop iniciado, ejecutar `npm run dev:infra`.
2. Ejecutar `npm run db:check`; debe indicar `No new upgrade operations detected`.
3. Ejecutar `npm run check`; todas las comprobaciones deben finalizar sin errores.
4. Ejecutar `npm run test:integration`; debe informar 21 pruebas superadas.
5. En la salida o con `-vv`, localizar `test_complete_call_is_persisted_replayed_and_isolated_by_rls`: debe completar la llamada sin API de IA.
6. Revisar `test_simulation_engine.py`: confirmar casos de fact bloqueado, dependencias, procedencia, objeciones, timeout, cuelgue, reunión y point of no return.
7. Revisar `test_simulation_integration.py`: confirmar replay ordenado, idempotencia y denegación a otro SDR, Candidate y otra organización.
8. Confirmar que no existen variables de proveedor LLM, llamadas HTTP del fake ni endpoints/UI de simulación añadidos en esta fase.

Comandos:

```powershell
npm run dev:infra
npm run check
npm run db:check
npm run test:integration
```

Al terminar:

```powershell
npm run infra:down
```

## Límites conocidos

- El analizador fake reconoce observaciones programadas y etiquetas de prueba; no realiza comprensión semántica real.
- La transacción de turno es adecuada para el fake sin I/O. La reserva durable y la ejecución fuera de una transacción larga se diseñarán al incorporar proveedor real.
- Solo se implementa la rama raíz; el modelo de bifurcación llega con coach/rewind.
- La regla de cualificación inicial exige problema e implicación descubiertos y pain del prospecto; se calibrará antes de evaluación productiva.
- No hay API, WebSocket, interfaz o transcript visible hasta el Checkpoint 8.

## Commit propuesto tras la aprobación

```text
feat(simulation): implement deterministic simulation engine
```
