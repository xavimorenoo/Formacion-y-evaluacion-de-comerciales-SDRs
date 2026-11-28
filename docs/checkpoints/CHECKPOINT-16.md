# Checkpoint 16 — Hiring / Candidate mode

Fecha: 2026-10-10. Estado: validación manual completada y aprobación de Xavier recibida para cerrar el 16, confirmar su commit y arrancar el 17. Checkpoint 15 cerrado en `4e05c02`.

## Entrega

Selección desde Cuenta para OrganizationAdmin/SalesManager: invitación por correo con dos o tres versiones publicadas, plazo de hasta treinta días, enlace de un uso, roster paginado, solicitud de evaluaciones, informes cerrados, comparación compatible y revocación con confirmación. Candidate acepta con el correo verificado de Auth y dispone de una pantalla específica con brief público, hipótesis, inicio/reanudación y un intento por asignación, Coach OFF. No puede consultar equipo, catálogo general, analítica de SDRs o evaluaciones ordinarias.

Resultados reservados al manager por defecto. Compartir permite sus informes sólo al completar toda la batería y mientras no esté revocada/expirada. Leer informes no solicita jobs; el manager los solicita expresamente. Comparación por versión exacta/rúbrica/condiciones y persona real, sin ranking. El enlace se entrega para compartir manualmente; no se envían mensajes externos.

Clean Architecture/SOLID: dominio frozen y validación pura; ciclo de vida e informes separados sobre ports; SQL/FastAPI/Auth en adaptadores/bootstrap; `AssessmentAccess` restringe la autorización del runner a la llamada asignada. Reutiliza motor, worker y proyección del informe, sin duplicar scoring. Dos tablas privadas nuevas (treinta en total), RLS forzada, FKs compuestas y grants mínimos. Decisiones en [ADR-010](../decisions/ADR-010-candidate-batteries-and-result-policy.md).

## Verificación

Proveedor local fake; no se ha publicado ni se ha llamado un proveedor real. Esquema estable con head `49cad21d185f`.

| Comprobación | Resultado final |
| --- | --- |
| `npm run check` | PASS: Ruff, formato, ESLint sin warnings, mypy sobre 236 fuentes, TypeScript, 283 tests backend y 37 frontend |
| Build PWA incluido en check | PASS: 41 recursos precacheados, 829,72 KiB |
| `npm run db:check` | PASS: sin diferencias entre modelos y migraciones |
| `npm run api:types` | PASS: contrato OpenAPI/TypeScript actualizado |
| `npm run test:integration` | PASS: 58/58, 321,88 s, PostgreSQL/Auth reales locales |
| Hiring E2E, escritorio y móvil | PASS: 2/2; invitación, llamadas, informes, evaluación, comparación y revocación |
| Regresión de manager/SDR/llamada/shell-PWA | PASS: 10/10, 3,9 min, escritorio y móvil |
| Formato del fixture tras ajustar encuadre de comparación | PASS: Prettier |

QA en `http://127.0.0.1:5173`, API en `http://127.0.0.1:8000`, Edge/msedge, escritorio 1365×900 y Pixel 7 emulado 393×800. Browser plugin not available; se usa el Playwright ya instalado y el script E2E del repositorio, sin nuevas dependencias.

| Comprobación de interfaz Hiring | Resultado |
| --- | --- |
| URL y título de selección, candidato e informe | PASS |
| Contenido significativo y estados tras las acciones | PASS |
| Overlay de framework | Ausente |
| Consola: errores y warnings | Ninguno relevante en el flujo probado |
| Overflow horizontal global | Ausente; las tablas tienen scroll contenido |
| Interacción | Crear/ocultar enlace → entrar/aceptar → finalizar dos llamadas → evaluar → comparar → cancelar/confirmar revocación |
| Informes sólo lectura | Ningún POST al abrir informes de selección/candidato |
| Capturas escritorio/móvil | Revisadas: gestión, Mis pruebas, llamada, comparación e informe |

Diez capturas fuera de Git en `C:/Users/<usuario>/AppData/Local/Temp/pein-checkpoint16-20261010`: `checkpoint-16-{manager,candidate,call,comparison,report}-{desktop,mobile}.png`. Los logs de validación local están ignorados en `.cache/checkpoint16-*.log`. El build mantiene dos avisos de anotaciones de la dependencia Zod; no afectan al resultado del build ni son errores de consola del navegador.

Pruebas de dominio: límites de batería/plazo/identidad, validación y hashing de token, expiración exacta y revocación. Integración: aceptación concurrente de un uso, inicio concurrente idempotente, staff incompatible, tenant/destinatario ajenos, Coach OFF, endpoints privados denegados, revocación, expiración antes y después de aceptar, resultados al completar todas las pruebas, jobs y comparaciones compatibles. SQL directo bajo runtime: flag manager insuficiente, resultados reservados invisibles, llamada del equipo no accesible/modificable y DELETE de slots denegado. Componentes: informes de selección sin POST automático, política de links/acciones y ocultación de datos al perder acceso.

Incidencias corregidas: recurrencia RLS al crear Candidate; guards PL/pgSQL con alias/registro incorrectos; columna de número de versión; alcance inicial de llamada antes de ligarla al slot; contexto de escenarios en lectura manager; fixture que intentaba cambiar un job ya finalizado; restricciones de tipos/lint de los nuevos fixtures. La prueba SQL descubrió una vía alternativa por `evaluation_own_read`: se restringe a propietario/rol ordinario activo, y Candidate utiliza únicamente su política de selección. Migraciones posteriores son acotadas a visibilidad de inicio, resultados y coste de planificación. Head `49cad21d185f`. La revisión visual corrigió estilos de tarjetas en Mis pruebas, el apilado de la cabecera manager, la navegación inferior del informe y un aviso de React Router mediante fallback de carga. Las capturas esperan contenido y encuadran la comparación tras resolverla.

La revisión automática rechazó un helper que reconstruía numerosas políticas: descartado y eliminado. Se aplicó en su lugar una migración acotada a `simulations_hiring_read`, conservando empresa, propietario, slot, versión y Coach OFF. También rechazó una propuesta posterior de reducir comprobaciones duplicadas en esa política; esa propuesta se eliminó sin aplicarse. La alternativa aprobada conserva literalmente la expresión vigente en una función SECURITY INVOKER sin grants de tabla adicionales; evita expansión reiterada de subplanes. Probe local de lectura vacía de turnos: planificación 426,379 → 23,782 ms, ejecución 35,182 → 3,331 ms. No representa un benchmark de producción. No se ejecutó ningún workaround para evitar las denegaciones.

## Cómo probarlo manualmente

Desde PowerShell en la raíz, con Docker Desktop arrancado:

```powershell
npm run dev:infra
npm run db:migrate
npm run dev
```

Abrir <http://127.0.0.1:5173>. Usar una cuenta OrganizationAdmin/SalesManager con organización y al menos dos escenarios publicados. El arranque/administración local existente sigue documentado en README; la guía completa de instalación, uso y administración continúa prevista en el 25.

1. En Cuenta, abrir «Selección de candidatos →». Introducir nombre/correo de otra cuenta confirmada, caducidad futura y dos o tres versiones. Crear invitación y conservar el enlace antes de ocultarlo.
2. En otra pestaña, abrir el enlace y entrar/registrarse con ese correo. Si requiere confirmación, confirmar y volver a abrir el enlace. Aceptar; aparece «Mis pruebas». Repetir el enlace consumido debe fallar.
3. Abrir brief público, escribir hipótesis e iniciar cada prueba. Coach no aparece. Conversar, finalizar y volver a Mis pruebas; no permite otro intento. Antes de completar la batería no ofrece informes.
4. Con política reservada, no hay informes para el candidato. Con «Disponibles al terminar todas las pruebas», tras completar toda la batería aparecen sus informes; no aparecen llamadas de otras personas.
5. Como manager, «Evaluar pruebas finalizadas», abrir informe y actualizar mientras termina el job. Confirmar puntuación/evidencias y ausencia de controles sobre la llamada del candidato.
6. Repetir con otro candidato sobre las mismas versiones. Seleccionar ambas baterías y comparar; sólo aparecen cohortes compatibles, por nombre y con denominadores, sin ranking.
7. Probar «Revocar invitación», cancelar con «Conservar» y luego confirmar. Candidate actualiza: estado Revocada y sin acciones. Llamada e informe dejan de ser accesibles; manager conserva evidencia.
8. Revisar móvil y escritorio, mensajes vacíos/error, navegación, salida de sesión y ausencia de datos privados tras recargar. Volver a entrar desde Cuenta → Mis pruebas.

Comprobaciones automáticas:

```powershell
npm run check
npm run db:check
npm run api:types
npm run test:integration
$env:PEIN_E2E_CHANNEL = 'msedge'
npm run test:e2e --workspace frontend -- hiring.spec.ts manager-dashboard.spec.ts sdr-dashboard.spec.ts text-simulation.spec.ts shell-pwa.spec.ts
```

## Checklist manual

- [ ] Sólo OrganizationAdmin/SalesManager gestiona selección; staff/correo equivocado no acepta la batería.
- [ ] Dos o tres versiones, plazo válido, token de un uso y enlace ocultable.
- [ ] Candidate ve únicamente su brief/pruebas, un intento/slot, Coach OFF y navegación de selección.
- [ ] Batería incompleta y política reservada no permiten informes.
- [ ] Compartir al completar permite sólo informes propios y sólo con invitación vigente.
- [ ] Manager solicita evaluación de pruebas cerradas; lectura de informe no crea jobs.
- [ ] Comparación exige resultados compatibles y dos personas distintas, sin ranking.
- [ ] Revocación/caducidad retiran acciones y acceso; manager conserva evidencia.
- [ ] Sin overflow global, consola/overlay de error o fuga de datos al cambiar sesión/empresa.

## Límites

Auth/datos privados en memoria; recargar requiere entrar. Sin correo automático, reintentos adicionales, cambio de batería ni resultados de aptitud para contratar. La UI ofrece últimas versiones del catálogo actual; API acepta versión sellada autorizada. Veinte baterías por página, comparación de dos a veinte seleccionadas (hasta sesenta llamadas). Revisión de performance/catálogo con volúmenes reales en el 23. Fake no acredita evaluación semántica real. Pixel 7 es emulación; iOS, dispositivos físicos y PWA de producción pendientes. Nada del 17-25 está iniciado.

## Inventario exacto

23 archivos creados y 25 modificados respecto a `4e05c02`. No se añaden dependencias.

### Creados

- `backend/app/hiring/api/routes.py`
- `backend/app/hiring/application/ports.py`
- `backend/app/hiring/application/reports.py`
- `backend/app/hiring/application/service.py`
- `backend/app/hiring/domain/models.py`
- `backend/app/hiring/infrastructure/repository.py`
- `backend/app/hiring/infrastructure/tables.py`
- `backend/migrations/versions/05ed5dbd5481_scope_candidate_start_visibility.py`
- `backend/migrations/versions/09a4b367eeb5_add_candidate_assessment_batteries.py`
- `backend/migrations/versions/17ef5601ab82_enforce_candidate_result_policy.py`
- `backend/migrations/versions/38b6059b2ae1_bound_simulation_visibility_planning.py`
- `backend/migrations/versions/49cad21d185f_restrict_ordinary_evaluation_visibility.py`
- `backend/tests/test_hiring_domain.py`
- `backend/tests/test_hiring_integration.py`
- `docs/checkpoints/CHECKPOINT-16.md`
- `docs/decisions/ADR-010-candidate-batteries-and-result-policy.md`
- `frontend/e2e/hiring.spec.ts`
- `frontend/src/features/hiring/CandidatePage.test.tsx`
- `frontend/src/features/hiring/CandidatePage.tsx`
- `frontend/src/features/hiring/HiringPage.tsx`
- `frontend/src/features/hiring/InvitationPage.tsx`
- `frontend/src/features/hiring/api.ts`
- `frontend/src/features/hiring/hiring.css`

### Modificados

- `README.md`
- `backend/app/bootstrap/application.py`
- `backend/app/bootstrap/authentication.py`
- `backend/app/bootstrap/metadata.py`
- `backend/app/identity/infrastructure/users.py`
- `backend/app/organizations/domain/roles.py`
- `backend/app/shared/http/session.py`
- `backend/app/simulations/api/routes.py`
- `backend/app/simulations/application/ports.py`
- `backend/app/simulations/application/service.py`
- `backend/tests/local_identity.py`
- `backend/tests/test_local_infrastructure.py`
- `docs/ARCHITECTURE.md`
- `docs/DOMAIN.md`
- `docs/PROGRESS.md`
- `docs/ROADMAP.md`
- `docs/SECURITY.md`
- `frontend/e2e/local-auth.ts`
- `frontend/src/app/router.tsx`
- `frontend/src/features/account/OrganizationPanel.tsx`
- `frontend/src/features/reports/ReportPage.test.tsx`
- `frontend/src/features/reports/ReportPage.tsx`
- `frontend/src/features/reports/api.ts`
- `frontend/src/features/simulations/SimulationPage.tsx`
- `frontend/src/shared/api/schema.d.ts`

## Commit propuesto y cierre

```text
feat(hiring): add candidate assessment workflows
```

Commit aprobado por Xavier tras completar la validación manual el 2026-10-10. La guía final de instalación/uso/admin permanece en el 25.

CHECKPOINT 16 VALIDADO Y APROBADO — autorizado cierre y arranque del 17.
