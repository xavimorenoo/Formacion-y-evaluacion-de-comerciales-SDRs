# Checkpoint 14 — Dashboard del SDR

Fecha: 2026-10-09. Checkpoint 13 validado manualmente y confirmado en `72ff2bc`. Validación manual completada y aprobada por Xavier el 2026-10-10; commit `9b502f9`. Checkpoint 15 autorizado.

## Implementado

`/app`, `/app/history` y `/app/analytics`: histórico propio, tendencias, progreso SPIN, recientes, enfoques de práctica, debilidades semánticas con evidencia, asignaciones y comparación inicial de intentos compatibles. Filtros de fechas UTC, escenario y asistencia; URL conserva selección y paginación. Estados vacíos, carga, error/reintento y Actualizar. Enlaces a llamada en curso/coach pendiente o al informe de una llamada finalizada.

No hay métricas demo inyectadas: las fuentes son simulaciones/evaluaciones persistidas del participante. Sin evaluación, pendiente, running, FAILED o destino inconsistente mantienen N/A y no entran en medias. GET nunca solicita jobs ni llama a IA. Abrir el informe conserva el flujo idempotente del 13. Fake se identifica y no genera debilidades semánticas.

Medias y tendencias separan rúbrica, asistencia, estado semántico, proveedor y modelo. SPIN usa sólo observaciones no nulas y muestra denominador/primer/último valor. Umbral de extracción baja orientativo 60, sin interpretación causal. Debilidad semántica exige feedback aceptado NEEDS_WORK y cita. Comparación inicial primera/última evaluación de la misma versión dentro de una serie compatible, con enlaces a ambos informes.

Asignaciones propias reales por versión sellada. Pendiente, plazo vencido, completada o escenario archivado; filtros del histórico no alteran asignaciones. Completar significa finalizar una llamada de esa versión iniciada después de la asignación y sin coach pendiente. No implica superar un score. Preparar/volver a practicar abre la versión exacta aunque exista una publicación posterior.

## Arquitectura y decisiones

Módulo `analytics`: dominio de lectura/agregación puro e inmutable; aplicación compone autorización y port segregado; infraestructura hace consultas SQL propias sin replays; API/bootstrap entregan el contrato e inyectan infraestructura. Mantiene Clean Architecture, SRP/ISP/DIP, sin repositorio genérico ni lógica SQL/IA en controladores. Reutiliza rúbrica, autorización y contextos existentes. Componentes frontend separados para filtro, histórico, progreso y asignaciones; tipos de OpenAPI y queries por usuario/organización/filtros, gcTime cero. Error de reautorización oculta también las opciones almacenadas en memoria.

Ampliación acotada de una fase validada, explicada antes de modificar: briefing admite `version_id` opcional para fijar la versión asignada; mantiene última versión como selección por defecto y comprueba escenario/tenant. No cambia motor o evaluación. HomePage sustituye el placeholder del 4 conservando la bienvenida y estados de cuenta sin organización.

GET `/v1/organizations/{organization_id}/analytics/me`. Autorización `simulation.read_own`; no parámetro de usuario/membresía y ninguna agregación de equipo. RLS y predicados explícitos de participante/empresa; Candidate no accede. Resultado incoherente pasa a INVALID sin score. DTO omite transcript, hipótesis, persona, reglas privadas, leases y hashes. Respuestas no-store; sin caché privada de PWA/localStorage.

Histórico de 20 por página e índice de participante/fecha/ID. Muestra de hasta 500 prácticas recientes para agregación, con aviso y total real; histórico puede paginar anteriores. Intervalo máximo 366 días; fecha de inicio y UTC como referencia. Hasta 10.000 páginas. Gráfico usa orden cronológico de intentos, con lista accesible de últimos 20 puntos por serie.

Migración Alembic `1dd083dcad5b`, 28 tablas privadas: nueva `scenario_assignments` con FK compuestas y trigger de versión sellada, RLS ENABLE/FORCE y sólo SELECT propio runtime. No nuevos permisos worker/migrator ni dependencias. Provisionador de QA exclusivamente local con UUID/roles/empresa/sellado validados, usando el contenedor de administración local. Creación/cancelación manager en el 15; benchmarking planificado en el 20. [ADR-008](../decisions/ADR-008-own-analytics-and-versioned-assignments.md), [arquitectura](../ARCHITECTURE.md#dashboard-propio--checkpoint-14), [dominio](../DOMAIN.md#progreso-propio-y-asignaciones--checkpoint-14), [seguridad](../SECURITY.md#analítica-propia--checkpoint-14).

## Verificación

| Comando | Resultado |
| --- | --- |
| `npm run check` | PASS final: lint/formato, mypy 208 fuentes, TS, 276 backend, 26 frontend y build PWA (32 recursos, 791,00 KiB) |
| `npm run db:migrate` / `npm run db:check` | PASS: head 1dd083dcad5b y ningún drift |
| `npm run api:types` | PASS: contratos generados |
| Integración | 50 casos cubiertos: suite completa 49 PASS + 1 expectativa de revisión Alembic anterior corregida; repetición dashboard/infraestructura 8 PASS |
| E2E Edge / Pixel 7 emulado | 30 casos cubiertos: pasada completa 29 PASS + 1 selector ambiguo corregido; repetición shell/PWA 4 PASS y dashboard 2 PASS |
| Proveedor real / publicación | No ejecutados |

Backend: null frente a cero, orden/denominadores SPIN, compatibilidad de versión/asistencia/evaluador, evidencia aceptada y exclusión de llamadas en curso/coach. Integración: evaluación pendiente/completa, destino inconsistente, aislamiento entre perfiles/empresa, Candidate, revocación, validación de filtros, RLS/grants, asignación idempotente/cancelada, contar llamadas posteriores, paginación estable de 21 intentos y briefing de versión anterior. Frontend: cuenta vacía, N/A, enlaces de reanudación, filtros/páginas, ocultación tras revocación, recuperación, cambio de organización, versión asignada/archivado y aviso de muestra.

Incidencias corregidas: dos FK de membresía coincidían en el nombre automático; se asignan nombres explícitos y la migración transaccional se aplica sin drift. El provisionador no puede consultar/escribir como migrator por RLS forzada; ahora utiliza exclusivamente administración del contenedor local, sin ampliar permisos. ESLint detectó Date.now en render; el vencimiento deriva del instante de actualización de la consulta. El primer fixture E2E asumía un DTO distinto; usa el tipo generado. Una etiqueta implícita de select incluía texto de opciones en Playwright: nombre accesible explícito y selector por rol. Captura inicial mostró bajo contraste del hover de Actualizar; se reutilizan botones secundarios del design system y se ajusta el scroll del panel al header fijo. La prueba previa de shell encontraba tanto el CTA como la navegación «Entrenar» en móvil; el selector ahora se limita a la navegación.

Evidencia local, ignorada en Git: `.cache/checkpoint14-e2e-full.log` (29/30, 3,7 min), `.cache/checkpoint14-e2e-shell-final.log` (4/4, 16,3 s) y `.cache/checkpoint14-e2e-dashboard-final.log` (2/2, 1,2 min). Es una verificación compuesta tras corregir fixtures; no se afirma una segunda pasada completa de 30/30. El intento de filtrar desde el script raíz no reenvió `--grep` y no descubrió tests; las repeticiones usan el script del workspace directamente.

Integración completa `.cache/checkpoint14-integration-full.log`: 49/50 en 228,75 s; única incidencia, el test de infraestructura esperaba el head del 13. Actualizado al head del 14 y repetidas las cuatro pruebas de infraestructura más las cuatro del dashboard: 8/8 en 24,23 s, `.cache/checkpoint14-integration-final-targets.log`. También es verificación compuesta, con todas las pruebas afectadas repetidas. Check final `.cache/checkpoint14-check-complete.log`: PASS; la prueba de resultado incoherente importa el adaptador desde su módulo propietario para respetar los exports explícitos de mypy. Build emite los avisos conocidos de anotaciones PURE de Zod/Rollup y termina correctamente. Logs de los recorridos finales de dashboard/shell sin ERROR ni Traceback.

## Cómo probarlo manualmente

PowerShell desde la raíz, con Docker Desktop activo:

```powershell
npm run dev:infra
npm run db:migrate
npm run dev
```

Frontend `http://127.0.0.1:5173`; API/Swagger `http://127.0.0.1:8000/docs`. Usa las cuentas locales de desarrollo (si faltan, `npm run seed:local` con API ya iniciada; credenciales privadas en `.cache/demo-accounts.json`). Entra como SDR de una empresa con al menos un escenario publicado. Crear/publicar escenario con admin/manager sigue los pasos del 6. La guía completa de instalación/usuario/admin sigue en el 25.

1. Inicio sin llamadas: total cero, ningún score inventado y sin asignaciones salvo las persistidas.
2. Entrenamiento → preparar hipótesis → Coach OFF → iniciar → confirmar varios turnos → finalizar → Ver informe. Espera la evaluación y vuelve mediante Entrenamiento → Inicio. Debe aparecer el intento con score real y enlace al informe.
3. Repite la misma versión/condición y abre su informe. En Analítica revisa tendencia, SPIN, denominadores, primero/último y comparación inicial con enlaces. Una versión nueva no se empareja con la anterior.
4. Haz una llamada con Coach ON o rewind. Debe quedar en serie asistida. Sin evaluación semántica, N/A y ausencia de debilidades confirmadas; no una valoración positiva ficticia.
5. Histórico: retoma una llamada activa; una llamada cerrada con coach pendiente vuelve a la llamada para resolverlo. Revisa una cerrada sin job: N/A hasta abrir su informe. FAILED no se reintenta desde el dashboard.
6. Aplica fechas (UTC y día final incluido), escenario y asistencia. Restablece. Histórico y Analítica conservan filtros por URL. Con 21 intentos, páginas 1/2 sin duplicados y Anterior/Siguiente correctos. Intervalo mayor que 366 días muestra error recuperable.
7. En la lista accesible del gráfico abre informes por teclado. Revisa extracción baja/feedback con cita en un resultado que lo contenga; fake no inventa juicio semántico.
8. Cambia empresa y cuenta: no deben aparecer intentos/opciones/asignaciones ajenos. Revoca membresía desde otro admin y usa Actualizar: los datos previos deben desaparecer. Candidate no accede al dashboard propio de práctica.
9. En móvil: formularios, filas, puntuaciones, botones, gráfico y comparación legibles; sin scroll horizontal global. Revisa foco con Tab/Enter en escritorio.

### Asignación local para QA

La gestión de asignaciones desde manager llegará en el 15. Para revisar el 14 ya existe persistencia y un comando local acotado. Obtén UUID de organización, versión sellada y **membresías** SDR/admin desde Swagger (GET miembros como admin; no uses el ID del perfil como membresía). Sustituye los marcadores:

```powershell
.tools/uv/bin/uv.exe run --directory backend python -m app.bootstrap.assign_local --organization UUID_ORGANIZACION --participant UUID_MEMBRESIA_SDR --scenario-version UUID_VERSION_SELLADA --assigned-by UUID_MEMBRESIA_ADMIN --due-days 7
```

Imprime el UUID de una asignación persistida; repetir el comando devuelve la existente activa. Sólo funciona contra el contenedor local de Pein. No modifica scores ni inventa llamadas. Actualizar dashboard SDR → Mis asignaciones → Preparar llamada → comprobar número de versión. Publicar otra versión después y repetir: el enlace sigue fijado a la asignada. Terminar una llamada iniciada tras asignación la marca completada. Archivado impide preparar; cancelada no aparece. Fecha de vencimiento sin terminar aparece como plazo vencido.

## Checklist para Xavier

- [ ] Histórico propio y reanudación/informe correctos; no score donde falta evaluación.
- [ ] Filtros, restablecer, UTC y paginación funcionan y se conservan por URL.
- [ ] SPIN muestra medias, denominadores y N/A; gráfico tiene valores accesibles.
- [ ] Comparación sólo con misma versión y condiciones; coach separado.
- [ ] Debilidades respaldadas por evidencia; fake no inventa crítica.
- [ ] Asignaciones persistidas conservan versión y estados derivados correctos.
- [ ] Cambio de empresa/cuenta y revocación no conservan datos ajenos.
- [ ] Desktop/móvil/teclado legibles y sin desbordamiento horizontal global.

## QA de interfaz

Entorno: Windows, Edge, `http://127.0.0.1:5173`, API local 8000, Supabase/Redis/worker locales, proveedor fake. Browser plugin not available: la skill de Browser no está en el catálogo; se usa Playwright existente sin instalar dependencias. Viewports desktop 1365×900 y Pixel 7 emulado (393×800 CSS).

Recorrido: cuenta SDR real añadida por manager → asignación versión 1 → publicar versión 2 → preparar v1 → dos llamadas/informes → dashboard → llamada asistida y activa → comparar/filtrar → Historial → informe. Las capturas se guardan fuera de Git en `C:/Users/<usuario>/AppData/Local/Temp/pein-checkpoint14-20261009/`.

| Comprobación | Estado |
| --- | --- |
| URL/título, contenido significativo y ausencia de overlay | PASS: Inicio, Historial e informe; título del progreso visible bajo header |
| Consola/browser errors | PASS: ningún pageerror ni mensaje console.error en ambos flujos del dashboard |
| Interacciones y estado real | PASS: llamadas/informes, versión asignada, separación por asistencia, filtros/restablecer y enlaces |
| Capturas desktop/móvil y ausencia de overflow | PASS: cuatro capturas inspeccionadas; sin overflow horizontal global |

Capturas de dashboard `checkpoint-14-desktop.png`, `checkpoint-14-mobile.png`; progreso `checkpoint-14-progress-desktop.png`, `checkpoint-14-progress-mobile.png`. Inspección final: filtros y controles legibles, contraste corregido, gráfico/lista accesible y progreso dispuesto en una columna en móvil. La cabecera y navegación fija cubren el contenido que pasa por detrás durante el scroll; el panel capturado se encuadra debajo de la cabecera. Sin overlays que bloqueen acciones.

## Archivos creados/modificados

<!-- INVENTORY_START -->
Creado: 28 archivos. Modificado: 23 archivos.

### Creados

- `backend/app/analytics/__init__.py`
- `backend/app/analytics/api/__init__.py`
- `backend/app/analytics/api/routes.py`
- `backend/app/analytics/application/__init__.py`
- `backend/app/analytics/application/dashboard.py`
- `backend/app/analytics/application/ports.py`
- `backend/app/analytics/domain/__init__.py`
- `backend/app/analytics/domain/models.py`
- `backend/app/analytics/domain/progress.py`
- `backend/app/analytics/infrastructure/__init__.py`
- `backend/app/analytics/infrastructure/repository.py`
- `backend/app/analytics/infrastructure/tables.py`
- `backend/app/bootstrap/assign_local.py`
- `backend/migrations/versions/1dd083dcad5b_add_private_sdr_practice_assignments.py`
- `backend/tests/test_analytics_domain.py`
- `backend/tests/test_analytics_integration.py`
- `docs/checkpoints/CHECKPOINT-14.md`
- `docs/decisions/ADR-008-own-analytics-and-versioned-assignments.md`
- `frontend/e2e/sdr-dashboard.spec.ts`
- `frontend/src/features/dashboard/AssignedScenarios.tsx`
- `frontend/src/features/dashboard/AttemptHistory.tsx`
- `frontend/src/features/dashboard/DashboardFilters.tsx`
- `frontend/src/features/dashboard/DashboardPage.test.tsx`
- `frontend/src/features/dashboard/DashboardPage.tsx`
- `frontend/src/features/dashboard/PerformanceReview.tsx`
- `frontend/src/features/dashboard/api.ts`
- `frontend/src/features/dashboard/dashboard.css`
- `frontend/src/features/dashboard/types.ts`

### Modificados

- `README.md`
- `backend/app/bootstrap/application.py`
- `backend/app/bootstrap/authentication.py`
- `backend/app/bootstrap/metadata.py`
- `backend/app/shared/http/session.py`
- `backend/app/simulations/api/routes.py`
- `backend/app/simulations/application/training.py`
- `backend/app/simulations/infrastructure/tables.py`
- `backend/tests/local_identity.py`
- `backend/tests/test_local_infrastructure.py`
- `docs/ARCHITECTURE.md`
- `docs/DOMAIN.md`
- `docs/PROGRESS.md`
- `docs/ROADMAP.md`
- `docs/SECURITY.md`
- `docs/checkpoints/CHECKPOINT-13.md`
- `frontend/e2e/local-auth.ts`
- `frontend/e2e/shell-pwa.spec.ts`
- `frontend/src/app/router.tsx`
- `frontend/src/features/dashboard/HomePage.tsx`
- `frontend/src/features/simulations/BriefingPage.tsx`
- `frontend/src/features/simulations/api.ts`
- `frontend/src/shared/api/schema.d.ts`
<!-- INVENTORY_END -->

## Límites

Muestra de 500, intervalo de 366 días, gráfico por orden (no escala temporal continua) y lista de últimos 20 puntos; límites visibles y documentados. Medias entre escenarios descriptivas, umbral 60 sin calibración empírica. Asignación completada no acredita calidad. Sin proveedor real, dispositivos físicos/iOS/tablet o producción PWA validados; esas fases siguen pendientes. Gestión manager, equipo, candidato, ranking, exportación y benchmarking completo fuera de este checkpoint. Sesión/datos exclusivamente en memoria frontend, recargar exige login.

## Commit propuesto, sin ejecutar

```text
feat(analytics): add SDR performance dashboard
```

Xavier completó y aprobó la validación manual el 2026-10-10 y autorizó cerrar esta entrega y comenzar el 15.

CHECKPOINT 14 COMPLETADO — esperando validación manual.
