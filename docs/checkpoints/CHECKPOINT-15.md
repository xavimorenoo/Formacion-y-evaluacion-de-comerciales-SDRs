# Checkpoint 15 — Dashboard de manager

Fecha: 2026-10-10. Checkpoint 14 validado manualmente por Xavier y confirmado en `9b502f9`. Checkpoint 15 validado y aprobado por Xavier, con autorización para commit e inicio del 16.

## Alcance autorizado

Equipo de SDR activos, detalle individual, SPIN agregado, comparación entre participantes sobre la misma versión y condiciones, debilidades comunes con evidencia, analítica por versión de escenario, creación/cancelación de asignaciones y filtros. OrganizationAdmin y SalesManager; Coach/SDR/Candidate no reciben permiso de manager. Candidatos y miembros sin rol SDR fuera de los resultados de equipo. No ranking ni inferencias causales.

## Implementado y decisiones

Módulo analytics del 14 ampliado con ports segregados de equipo/asignaciones/informes, agregación pura y consultas acotadas. Muestra global de hasta 500 intentos recientes; total real y aviso; equipo y asignaciones paginados en grupos de 20, con búsqueda de nombre. Medias ponderadas por intentos y denominadores no nulos explícitos. Comparación de personas exige misma versión, rúbrica, asistencia y estado/proveedor/modelo semántico. Una debilidad común exige dos personas con NEEDS_WORK aceptado y citas; deduplicación por participante/llamada/criterio.

Migración Alembic `2f4721a2381f`: lectura manager con RLS ordinaria, empresa y rol actual verificados; acceso a replay únicamente para informe finalizado de SDR seleccionado, nunca para llamadas activas. Escritura de jobs permanece propia. Asignaciones con unicidad parcial activa, INSERT controlado y UPDATE sólo de cancelled_at; auditoría y operación idempotente. Bloqueo advisory de empresa coordinado con cambios de miembros y reautorización después de esperar. No nuevas tablas, dependencias, SECURITY DEFINER ni permisos públicos.

Ampliaciones anteriores explicadas antes de editar: helper SQL compartido del dashboard propio para mantener la misma validación de resultados; proyección de informe reutilizada desde el 13 con autorización manager específica; vista del informe en modo sólo lectura, sin solicitar evaluación ni navegar a una llamada ajena. Se conserva la experiencia propia. La guía de instalación/uso/admin permanece en el 25.

`/app/team`: equipo, SPIN, comparaciones, evidencia común, analítica por versión y asignaciones. Acceso en escritorio desde Equipo; en móvil desde Cuenta → Ver equipo. Filtros UTC/escenario/asistencia/nombre y páginas independientes para equipo/asignaciones. `/app/team/:participantId`: histórico, progreso y asignaciones activas del SDR; no ofrece reanudación de llamadas ajenas. `/team-report/:organizationId/:participantId/:simulationId`: informe completo finalizado de solo lectura. Sin job muestra «Evaluación aún no solicitada», sin POST automático. Los endpoints ordinarios de motor, WebSocket, informe y evaluación siguen propios.

Clean Architecture: dominio puro/inmutable, aplicación sin SQL/FastAPI/SDK, adaptadores en infraestructura y composición en bootstrap. SRP separa agregación, autorización, asignación e informe; ISP/DIP separan sus ports y dependencias. Componentes frontend para filtros, insights y asignaciones, tipos OpenAPI y consultas por usuario/empresa/SDR/filtros, gcTime cero. Un error de reautorización oculta también opciones/asignaciones/formulario. Respuestas no-store, sin caché privada PWA/localStorage.

La media general de equipo pondera intentos; la comparación presenta la media/count de cada persona y ordena por nombre, sin ranking. SPIN acompaña cada media de intentos y personas. Analítica por escenario mantiene versiones separadas y N/A cuando falta resultado. Asignación completada significa finalizar una llamada de la versión iniciada después de asignar, sin coach pendiente; no acredita competencia ni exige score.

Destino/plazo de asignación inmutables: repetir con el mismo plazo devuelve la activa; otro plazo genera conflicto que pide cancelar/recrear. Plazo opcional futuro, máximo 365 días. Cancelación idempotente con confirmación UI, conserva historial y desaparece de las asignaciones propias activas. Auditoría una sola vez por cambio. Creación bloquea también escenario hasta confirmar para coordinar archivo. Asignaciones independientes del intervalo/escenario/asistencia del histórico, filtradas por nombre.

Selector acotado a 200 versiones publicadas por título, con aviso. Opciones de escenario de equipo proceden de esas publicaciones y de la muestra; detalle conserva las opciones de todos sus intentos. API acepta cualquier versión válida autorizada; ampliar el catálogo para empresas grandes queda registrado para el 23. No hay nuevas tablas/dependencias ni cambios de worker. [ADR-009](../decisions/ADR-009-manager-analytics-and-readonly-reports.md), [arquitectura](../ARCHITECTURE.md#dashboard-de-manager--checkpoint-15), [dominio](../DOMAIN.md#analítica-del-equipo--checkpoint-15) y [seguridad](../SECURITY.md#analítica-e-informes-de-equipo--checkpoint-15).

## Verificación

| Comando | Resultado |
| --- | --- |
| `npm run check` | PASS final: lint/formato, mypy 222 fuentes, TypeScript, 280 backend, 32 frontend y build PWA (36 recursos, 810,52 KiB) |
| `npm run db:migrate` / `npm run db:check` | PASS: head 2f4721a2381f y sin drift |
| `npm run api:types` | PASS: contratos generados |
| PostgreSQL/RLS | 54 casos cubiertos: pasada completa 53 PASS; caso adicional de dos empresas y repetición de equipo 4/4 PASS |
| E2E Edge / Pixel 7 emulado | PASS: 10/10, manager, dashboard propio, simulación/informe, shell y PWA en ambos viewports |
| Proveedor real / publicación | No ejecutados |

Dominio: compatibilidad entre personas, promedio por SDR, versiones/asistencia, null y denominadores, evidencia aceptada/citada/deduplicada y exclusión de pendientes/coach. Integración: roles, tenant, revocación, informe finalizado seleccionado, endpoints propios sin ampliación, INSERT de evaluación ajena denegado por PostgreSQL, asignaciones/plazo/conflicto/cancelación/auditoría y lectura SDR. UI: filtros/páginas/enlaces, confirmación y ocultación al revocar, informe manager sin solicitud/controles ajenos.

Caso adicional: actor autorizado en dos empresas, con el mismo SDR en ambas; no puede mezclar membresías, llamadas o versiones al consultar/asignar. Revocar el rol manager impide lectura y escritura. La suite completa se inició antes de añadir ese caso: `.cache/checkpoint15-integration-full.log`, 53/53 en 226,87 s; después `.cache/checkpoint15-integration-team-final.log`, cuatro de equipo incluyendo el nuevo en 30,85 s. Verificación compuesta, sin afirmar una segunda pasada completa de 54. Check final `.cache/checkpoint15-check-ready.log`: PASS, después del ajuste responsive y el caso nuevo. Build mantiene los avisos conocidos de anotaciones PURE de Zod/Rollup y termina correctamente.

Incidencias corregidas: el fixture RLS necesitaba llamada cerrada y contexto completo de autorización para comprobar INSERT bajo SELECT manager; repetido con denegación 42501. TypeScript detectó tipos ampliados en fixtures y accesos potencialmente indefinidos a IDs; corregidos con DTO generado y aserciones sobre fixtures comprobados. Vitest en sandbox falló al renombrar su caché temporal (EPERM); se ejecuta local fuera del sandbox. La primera navegación E2E tras login en Vite necesitó una espera mayor de 5 s (hasta 15 s), y se usó selector exacto para «SDRs seleccionados». Las capturas mostraron selectores estrechos: filtros distribuidos en grid y asignación de móvil en una columna, con selección de versión legible. El aviso de shell offline del 4 se cierra mediante su control durante la captura. No se ocultan fallos con reintentos automáticos.

## Cómo probarlo manualmente

PowerShell desde la raíz, con Docker Desktop activo:

```powershell
npm run dev:infra
npm run db:migrate
npm run dev
```

Frontend `http://127.0.0.1:5173`; Swagger `http://127.0.0.1:8000/docs`. Cuentas locales: `npm run seed:local` con API iniciada si faltan; credenciales privadas en `.cache/demo-accounts.json`. Prepara admin/manager y dos SDRs activos en una misma empresa, con escenario publicado. Cuenta permite al admin añadir cuentas existentes y roles. La guía completa de instalación/uso/admin sigue en el 25.

1. Como cada SDR, termina prácticas de la misma versión Coach OFF y abre los informes para solicitar evaluación. Añade una Coach ON, una activa y otra finalizada sin abrir el informe propio.
2. Como SalesManager, entra en Equipo o Cuenta → Ver equipo. Revisa SDRs activos, intentos, última práctica y evaluadas en muestra. Sin evaluación no se inventan puntuaciones. SPIN muestra N/A/denominadores; fake no genera debilidades semánticas. Para evidencia común necesitas resultados aceptados con citas en dos personas.
3. Compara sólo misma versión/condiciones; una versión nueva o asistencia diferente se separa. Analítica de escenarios mantiene versiones. Filtra nombre, fechas UTC con último día incluido, escenario/asistencia; restablece. Con más de 20 SDRs/asignaciones, revisa páginas independientes. Intervalo mayor que 366 días da error recuperable.
4. Ver detalle conserva filtros y ofrece informes finalizados; activa/coach pendiente no tiene Retomar. Abre informe, navega a citas/turnos por teclado y vuelve al SDR. Informe sin job muestra ausencia de evaluación; Actualizar sólo consulta, no solicita un job del compañero.
5. Asigna SDR y versión publicada exacta con plazo futuro opcional. Repetir devuelve la misma activa; otro plazo exige cancelar/recrear. Como SDR en otra sesión, Actualizar → Mis asignaciones → Preparar llamada conserva la versión aunque se publique otra. Terminar una llamada iniciada después la completa, sin exigir score.
6. Cancelar → Conservar mantiene la asignación; Confirmar cancelación muestra Cancelada en equipo y desaparece en el dashboard propio. Puede recrearse. Escenario archivado no está entre versiones asignables y conserva ese estado en asignaciones previas. Filtros de histórico no cambian asignaciones.
7. Cambia empresa/cuenta y revoca manager/SDR desde otra sesión admin; Actualizar oculta datos/opciones antiguos. Coach/SDR/Candidate no leen equipo ni asignan. Swagger con empresa/destinatario ajeno: 404/403. Endpoints ordinarios de report/job/motor siguen propios.
8. Revisa escritorio/móvil, foco Tab/Enter, contraste, selects, filas y cancelación sin scroll horizontal global. Emulación no sustituye dispositivos físicos del 21.

Comprobaciones reproducibles, con puertos 8000/5173 libres para E2E:

```powershell
npm run check
npm run test:integration
$env:PEIN_E2E_CHANNEL = 'msedge'
npm run test:e2e --workspace frontend -- manager-dashboard.spec.ts
npm run test:e2e --workspace frontend -- manager-dashboard.spec.ts sdr-dashboard.spec.ts text-simulation.spec.ts shell-pwa.spec.ts
```

La suite utiliza cuentas/organizaciones temporales y fake; limpia únicamente sus fixtures y gestiona sus servidores.

## Checklist para Xavier

- [ ] Equipo y detalle muestran sólo SDRs activos de la empresa seleccionada.
- [ ] Filtros, UTC, restablecer y páginas conservan selección.
- [ ] SPIN muestra N/A/denominadores y separa condiciones/versiones.
- [ ] Comparaciones y evidencia común tienen procedencia correcta, sin ranking.
- [ ] Informe manager de solo lectura, sin acciones sobre llamadas ajenas.
- [ ] Asignar/repetir/cancelar funciona y SDR abre la versión fijada.
- [ ] Completitud, cancelación, plazo y archivo reflejan datos persistidos.
- [ ] Cambio de empresa/cuenta y revocación ocultan datos/opciones previos.
- [ ] Escritorio/móvil/teclado legibles, sin overflow global.

## QA de interfaz

Windows, Edge, API 8000, frontend 5173, Supabase/Redis/worker locales, proveedor fake. Browser plugin not available: no está la skill de Browser en catálogo; se usa Playwright existente sin nuevas dependencias. Desktop 1365×900 y Pixel 7 emulado 393×800 CSS.

Recorrido: admin crea empresa y dos versiones → incorpora manager y dos SDRs → prácticas/evaluaciones persistidas → Cuenta → equipo/SPIN/comparación → asigna v1 → SDR la completa → segunda asignación/cancelación → filtra/restablece → detalle → informe sin job, sin POST de evaluación. Capturas fuera de Git en `C:/Users/<usuario>/AppData/Local/Temp/pein-checkpoint15-20261010/`: equipo, SPIN, asignaciones, detalle e informe en ambos viewports. Diez capturas finales inspeccionadas: contenido legible, selectores de versión ajustados y sin scroll horizontal global. El scroll vertical permite acceder a todas las secciones.

| Comprobación visual/funcional | Resultado |
| --- | --- |
| Identidad de página | PASS: URL de equipo y títulos de equipo, detalle e informe |
| Contenido significativo | PASS: encabezados, contadores, SDRs, datos persistidos y estados vacíos explícitos |
| Overlay de framework | PASS: sin overlay de Vite |
| Consola | PASS: sin errores de página ni mensajes de error/warning de la aplicación |
| Capturas | PASS: cinco estados en escritorio y móvil, inspeccionados tras el ajuste responsive |
| Interacciones | PASS: filtros/restablecer, asignar/completar/cancelar, detalle e informe de solo lectura |

Regresión final: `.cache/checkpoint15-e2e-regression.log`, 10/10 en 3,1 min; manager, analítica propia, simulación de texto/informe, shell y PWA en escritorio y móvil. No es la suite E2E completa ni una prueba de proveedor real. Dispositivos físicos/iOS/tablet pendientes del 21. Puede instalarse Browser para futuras revisiones dentro de la app; esta entrega usa la alternativa admitida por la skill de QA.

## Archivos creados/modificados

<!-- INVENTORY_START -->
Creado: 24 archivos. Modificado: 29 archivos.

### Creados

- `backend/app/analytics/api/team_routes.py`
- `backend/app/analytics/application/assignments.py`
- `backend/app/analytics/application/team_dashboard.py`
- `backend/app/analytics/application/team_ports.py`
- `backend/app/analytics/application/team_reports.py`
- `backend/app/analytics/domain/team.py`
- `backend/app/analytics/domain/team_progress.py`
- `backend/app/analytics/infrastructure/assignment_repository.py`
- `backend/app/analytics/infrastructure/read_models.py`
- `backend/app/analytics/infrastructure/team_reports.py`
- `backend/app/analytics/infrastructure/team_repository.py`
- `backend/migrations/versions/2f4721a2381f_add_scoped_manager_analytics_and_.py`
- `backend/tests/test_team_analytics_domain.py`
- `backend/tests/test_team_analytics_integration.py`
- `docs/checkpoints/CHECKPOINT-15.md`
- `docs/decisions/ADR-009-manager-analytics-and-readonly-reports.md`
- `frontend/e2e/manager-dashboard.spec.ts`
- `frontend/src/features/team/TeamAssignments.tsx`
- `frontend/src/features/team/TeamInsights.tsx`
- `frontend/src/features/team/TeamPage.test.tsx`
- `frontend/src/features/team/TeamPage.tsx`
- `frontend/src/features/team/api.ts`
- `frontend/src/features/team/team.css`
- `frontend/src/features/team/types.ts`

### Modificados

- `README.md`
- `backend/app/analytics/application/dashboard.py`
- `backend/app/analytics/infrastructure/repository.py`
- `backend/app/analytics/infrastructure/tables.py`
- `backend/app/bootstrap/application.py`
- `backend/app/bootstrap/authentication.py`
- `backend/app/evaluations/application/report.py`
- `backend/app/organizations/domain/roles.py`
- `backend/app/organizations/infrastructure/repository.py`
- `backend/app/shared/http/session.py`
- `backend/app/simulations/infrastructure/repository.py`
- `backend/app/simulations/infrastructure/tables.py`
- `backend/tests/test_analytics_integration.py`
- `backend/tests/test_local_infrastructure.py`
- `docs/ARCHITECTURE.md`
- `docs/DOMAIN.md`
- `docs/PROGRESS.md`
- `docs/ROADMAP.md`
- `docs/SECURITY.md`
- `docs/checkpoints/CHECKPOINT-14.md`
- `frontend/src/app/router.tsx`
- `frontend/src/features/account/OrganizationPanel.tsx`
- `frontend/src/features/dashboard/AttemptHistory.tsx`
- `frontend/src/features/dashboard/DashboardFilters.tsx`
- `frontend/src/features/dashboard/PerformanceReview.tsx`
- `frontend/src/features/reports/ReportPage.test.tsx`
- `frontend/src/features/reports/ReportPage.tsx`
- `frontend/src/features/reports/api.ts`
- `frontend/src/shared/api/schema.d.ts`
<!-- INVENTORY_END -->

## Commit autorizado

`feat(analytics): add manager team analytics`

Xavier ha aprobado el 15 y autorizado su cierre y el inicio del 16. La guía de instalación/uso/admin permanece en el 25.

CHECKPOINT 15 VALIDADO Y APROBADO — cierre autorizado.
