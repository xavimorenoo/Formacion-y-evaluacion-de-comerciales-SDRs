# Checkpoint 19 — Spectator + Moment Library

Entrega técnica: 2026-10-16. Validado manualmente y aprobado por Xavier el 2026-10-16. Desarrollo inicial: 2026-10-15. Checkpoints 0-18 aprobados; el 18 quedó cerrado en `337fbab`. Xavier autorizó el 19 y aplazó mejoras adicionales de voz/IA a versiones posteriores. Xavier autoriza cerrar y confirmar el 19 y comenzar el 20. Sin despliegue.

## Alcance entregado

Un manager revisa el informe de una llamada ordinaria propia o de un SDR activo del equipo y confirma su publicación interna. El replay contiene transcript anotado, timeline, estados, coach y evaluación completada disponible al publicar. Los miembros activos ordinarios pueden abrirlo desde Biblioteca, buscar en el transcript y navegar desde eventos/citas hasta el turno correspondiente. Candidate y pruebas de selección quedan excluidos.

En un turno SDR, manager publica un buen momento con título, explicación, SPIN opcional y objeción activada opcional. Coach propone y manager confirma o retira desde Propuestas. La cita exacta, industria, persona y producto se obtienen del servidor. Biblioteca ofrece búsqueda y filtros SPIN/objeción/industria/persona/producto, con doce elementos por página. Cada momento abre su turno en el contexto del replay.

Retirar un replay oculta la copia y sus momentos, incluso si la vista estaba abierta. Su URL no se reactiva; una nueva publicación requiere otro ID. Retirar un momento es irreversible para ese ID. No se añaden detección automática por IA, nuevas llamadas a proveedor, audio compartido ni cambios de motor, scoring o voz.

## Decisiones y arquitectura

- Nuevo módulo `learning`: tipos e invariantes en dominio, ports y workflow en aplicación, adaptadores SQL/origen e interfaces HTTP. FastAPI/SQLAlchemy quedan fuera de dominio/aplicación. Bootstrap inyecta dependencias. SRP separa origen, proyección, curación y persistencia; ISP y DIP mantienen contratos sustituibles. No se añaden dependencias.
- La publicación reutiliza `PostCallReports`, acceso propio y lector autorizado de informes de SDR. Se materializa una copia; las políticas de simulaciones, eventos, evaluaciones y selección no se amplían. Compartir no ejecuta otro análisis ni evaluación.
- La copia es inmutable y conserva sólo la evaluación completada disponible. Pendiente/fallida se omite; no se actualiza cuando termina el worker. La UI explica la revisión y el contenido compartido. Sin audio, estadísticas privadas de voz, prompts ni snapshots del motor.
- La referencia del momento conserva el turno y su rama originales. Los turnos heredados tras rewind son válidos; los descartados no. SPIN es clasificación editorial y no recalcula puntuaciones; objeción debe figurar en los eventos efectivos.
- Escrituras con reautorización y bloqueo de organización, UUID idempotente y comparación de contenido. Moderación con revisión esperada y transición explícita. Publicación/retirada/creación/moderación quedan auditadas.
- Migración `975d1408d700` desde `374546a75919`: dos tablas privadas, 33 tablas totales: 30 con RLS forzada y tres catálogos RBAC estáticos de sólo lectura para runtime, FK compuestas, triggers de cita/ruta/contexto y privilegios UPDATE por columnas. Tres capacidades y nueve vínculos RBAC. Sin grants públicos ni de worker. Listados de replays consultan sólo resumen.
- Rutas React diferidas y componentes de informe reutilizados con etiquetas SDR. Consultas separadas por usuario/organización, `gcTime: 0`, HTTP `no-store` y sin caché privada PWA. Replay refresca acceso cada diez segundos y al recuperar foco; ante denegación oculta el contenido anterior. Abrir un enlace sin sesión conserva su destino durante el login en el estado del router; sólo admite rutas internas de replay, sin URLs externas ni persistencia de sesión.

[ADR-013](../decisions/ADR-013-internal-replays-and-editorial-moments.md) explica alternativas, permisos, retención y límites. La guía completa de instalación/uso/admin permanece en el Checkpoint 25; README mantiene arranque y uso local.

## Verificación automatizada

| Comprobación | Resultado |
| --- | --- |
| `npm run check` | PASS; lint/formato, mypy 283 fuentes, TypeScript, 358 backend, 49 frontend y build PWA |
| `npm run db:check` | PASS; sin drift, head `975d1408d700` |
| `npm run api:types` | PASS; contrato TypeScript regenerado |
| Integración específica learning | PASS; 5/5 en 46,77 s |
| `npm run test:integration` | PASS; 70/70 en 497,57 s |
| E2E learning escritorio/móvil | PASS; recheck final 4/4 en 2,1 min, incluido retorno tras login |
| Regresión E2E conjunta | PASS; 22/22 en 6,5 min, con cuatro recorridos learning y dieciocho anteriores |
| `git diff --check` | PASS |

Build PWA final: 52 recursos / 874,68 KiB, con biblioteca y replay cargados de forma diferida. `npm run check` repetido tras corregir el retorno del login: PASS. Sin dependencias nuevas ni caché de datos privados.

Pruebas nuevas: catorce unidades de modelos/capacidades y cinco de integración con Auth/PostgreSQL reales locales. Cubren publicación autorizada, lectura sin acceso a la llamada original, Candidate/tenant ajenos, propuestas y moderación, idempotencia/conflictos, filtros, citas/turnos/objeciones inválidas, baja del espectador, retirada irreversible y rama heredada frente a descartada. SQL directo como `pein_runtime` rechaza una cita falsificada, devuelve cero filas con tenant ajeno y verifica grants restringidos. Catálogo de capacidades y recuento de tablas privadas comprobados.

Dos recorridos nuevos por viewport: manager publica/filtra/abre contexto/retira; Coach propone y manager confirma, seguido de retirada externa con replay abierto. Selección de SPIN y contexto con controles reales; no se simula la API de aprendizaje. Dos unidades frontend comprueban retorno al replay y rechazo de destino externo. La aplicación usa proveedores fake, sin red externa.

Incidencias de QA: la ejecución inicial detectó selectores de etiquetas de select ambiguos y un acceso erróneo a `.profile.id` en el fixture E2E; corregidos usando roles accesibles y el contrato real de `/v1/me`. Se corrigió la reconstrucción tipada de SPIN desde SQL para evitar warnings de serialización. Docker Desktop estaba parado al retomar el 16; se inició y `dev:infra` recuperó el stack. Se canceló la espera de servidor no disponible y no se cuenta como prueba completada. La migración aún no confirmada incorporó después el seed idempotente de capacidades; se aplicaron localmente esas mismas inserciones sin resetear datos. No son cambios a una migración ya publicada.

La ejecución conjunta de 22 recorridos pasó antes del último ajuste de acceso por enlace. Esa revisión detectó que el login perdía el destino de una URL abierta sin sesión: ahora conserva una ruta interna de replay validada en el estado del router. Los cuatro recorridos learning se repitieron y pasaron en 2,1 min, añadiendo recarga/autenticación/retorno en ambos tamaños. No se repite integración SQL porque el backend no cambia.

## QA del frontend

Entorno: Windows, Edge instalado, Playwright existente, API `http://127.0.0.1:8000`, frontend `http://127.0.0.1:5173`, Supabase/Auth/PostgreSQL y worker locales. Escritorio 1365×900; Pixel 7 emulado 393×800. Browser plugin no disponible; se usa Playwright sin instalar dependencias. Edge conserva la compatibilidad de micrófono sintético verificada en el 18 para la regresión de voz.

| Comprobación renderizada | Resultado y evidencia |
| --- | --- |
| Identidad | PASS; URL `/replay/...` y título `Pein · Replay compartido` |
| Contenido significativo | PASS; transcript, citas, filtros, formulario y tarjetas visibles |
| Overlay | PASS; sin overlay Vite en las capturas de los recorridos nuevos |
| Consola | PASS; sin errores/warnings ni `pageerror` en el recorrido principal de manager |
| Responsive | PASS; sin overflow horizontal global; controles apilados y accesibles con scroll móvil |
| Interacción | PASS; compartir, marcar, filtrar, contexto seleccionado, proponer, confirmar y retirar |

Catorce capturas fuera de Git: `C:/Users/<usuario>/AppData/Local/Temp/pein-checkpoint19-20261016/checkpoint-19-{replay,curation,library,context,withdrawn,proposal,revoked-open}-{desktop,mobile}.png`. Inspección visual de transcript, formulario, filtros/tarjetas, turno resaltado y aviso de acceso retirado en escritorio/móvil. El informe y los filtros largos requieren scroll vertical. El estado retirado oculta el informe y ofrece volver a la biblioteca/reintentar. La comprobación de consola anterior se limita al recorrido instrumentado; el 404 de retirada es esperado.

## Comandos para reproducir

Desde la raíz, con Docker Desktop arrancado:

```powershell
npm run dev:infra
npm run dev
```

En otra terminal, si necesitas cuentas locales por rol:

```powershell
npm run seed:local
```

Credenciales sólo en `.cache/demo-accounts.json`, ignorado. Entrar en `http://127.0.0.1:5173/login`, elegir organización y usar una llamada ordinaria finalizada. Una cuenta manager puede crear/publicar un escenario y realizar su práctica para empezar. Las sesiones están en memoria: al recargar hay que entrar otra vez. Conservar proveedores fake para reproducir la QA sin credenciales externas.

Comprobación técnica: parar API/frontend de desarrollo antes de E2E, que inicia sus servidores. Ejecutar integración y E2E por separado.

```powershell
npm run db:migrate
npm run db:check
npm run api:types
npm run check
npm run test:integration
$env:PEIN_E2E_CHANNEL = 'msedge'
npm run test:e2e -- learning-library.spec.ts voice-simulation.spec.ts text-simulation.spec.ts hiring.spec.ts scenario-builder.spec.ts scenario-generator.spec.ts shell-pwa.spec.ts
git diff --check
```

`msedge` requiere Edge instalado. La emulación móvil no acredita iOS ni un dispositivo físico. Validación PWA por dispositivo y guía final permanecen en el 21/25.

## Validación manual

- [x] Como manager, finalizar una llamada propia o de un SDR activo y abrir su informe. Revisar el contenido; publicar está deshabilitado hasta confirmar la revisión.
- [x] Publicar y abrir el replay: transcript, timeline, evaluación disponible y navegación por citas/eventos. No hay controles de ejecución ni audio.
- [x] Abrir o recargar el enlace sin sesión: entrar devuelve al replay compartido, sujeto a permisos vigentes.
- [x] Marcar un turno SDR con título, explicación y SPIN. Comprobar cita exacta y contexto fijo; no se permite marcar al prospecto.
- [x] En Biblioteca, buscar y combinar filtros; un filtro sin coincidencias muestra vacío. **Ver turno en contexto** abre y resalta el turno correcto.
- [x] Como Coach, abrir un replay compartido y proponer. Como manager, confirmar desde **Propuestas por revisar** y comprobar que aparece en **Buenos momentos**. SDR sólo consulta publicados.
- [x] Retirar un momento; desaparece del catálogo publicado. Retirar el replay oculta todos sus momentos y la URL anterior devuelve acceso no disponible.
- [x] Mantener un replay abierto en otra sesión y retirarlo: al refrescar acceso desaparece el contenido. Comprobar también baja de la membresía del espectador y usuario de otra organización.
- [x] Candidate no accede a biblioteca/replay y su llamada no puede compartirse. Coach no puede publicar/retirar replays ni confirmar propuestas.
- [x] Revisar escritorio y móvil: controles legibles y alcanzables con scroll vertical, sin desplazamiento horizontal global.
- [x] Comprobar una copia publicada antes de finalizar evaluación: explica su carácter congelado y no añade después la evaluación. Retirar/publicar genera URL nueva.

## Límites conocidos

Las copias conservan el contenido al publicar y no se actualizan. La baja del participante original no retira una publicación ya curada; manager debe retirarla expresamente. Retirada es ocultación, no borrado físico. Una política de retención/borrado deberá incluir original, copia y momentos conjuntamente. La comprobación periódica de acceso no puede deshacer lo ya leído o copiado y puede pausarse en pestañas inactivas; las nuevas peticiones siempre reautorizan.

Facetas limitadas a 200 valores distintos por dimensión, búsqueda hasta 120 caracteres y páginas de doce. No hay sugerencias automáticas por IA, reproducción de audio ni nuevas métricas. Calidad de proveedores reales, iOS, auditoría de producción y performance dedicada permanecen fuera de esta entrega. Se mantiene el alcance de voz/IA aprobado del 18.

## Inventario exacto

24 archivos creados y 23 modificados respecto a `337fbab`. No se añaden dependencias. Capturas, logs y auxiliares de QA están fuera de Git.

### Creados

- `backend/app/learning/__init__.py`
- `backend/app/learning/api/__init__.py`
- `backend/app/learning/api/routes.py`
- `backend/app/learning/application/__init__.py`
- `backend/app/learning/application/ports.py`
- `backend/app/learning/application/service.py`
- `backend/app/learning/domain/__init__.py`
- `backend/app/learning/domain/models.py`
- `backend/app/learning/infrastructure/__init__.py`
- `backend/app/learning/infrastructure/repository.py`
- `backend/app/learning/infrastructure/source.py`
- `backend/app/learning/infrastructure/tables.py`
- `backend/migrations/versions/975d1408d700_add_internal_replays_and_curated_moments.py`
- `backend/tests/test_learning_domain.py`
- `backend/tests/test_learning_integration.py`
- `docs/checkpoints/CHECKPOINT-19.md`
- `docs/decisions/ADR-013-internal-replays-and-editorial-moments.md`
- `frontend/e2e/learning-library.spec.ts`
- `frontend/src/features/learning/LearningPage.tsx`
- `frontend/src/features/learning/MomentComposer.tsx`
- `frontend/src/features/learning/ReplayPage.tsx`
- `frontend/src/features/learning/ShareReplayControls.tsx`
- `frontend/src/features/learning/api.ts`
- `frontend/src/features/learning/learning.css`

### Modificados

- `README.md`
- `backend/app/bootstrap/application.py`
- `backend/app/bootstrap/authentication.py`
- `backend/app/bootstrap/metadata.py`
- `backend/app/organizations/domain/roles.py`
- `backend/app/shared/http/session.py`
- `backend/tests/test_local_infrastructure.py`
- `docs/AI_ARCHITECTURE.md`
- `docs/ARCHITECTURE.md`
- `docs/DATABASE.md`
- `docs/DOMAIN.md`
- `docs/PROGRESS.md`
- `docs/ROADMAP.md`
- `docs/SECURITY.md`
- `frontend/src/app/layout/navigation.ts`
- `frontend/src/app/router.tsx`
- `frontend/src/features/auth/LoginPage.test.tsx`
- `frontend/src/features/auth/LoginPage.tsx`
- `frontend/src/features/reports/ConversationReview.tsx`
- `frontend/src/features/reports/ReportPage.tsx`
- `frontend/src/features/reports/ScoreSummary.tsx`
- `frontend/src/features/simulations/TrainingPage.tsx`
- `frontend/src/shared/api/schema.d.ts`

## Commit propuesto y cierre

```text
feat(training): add spectator mode and moment library
```

Cierre y commit del 19 autorizados por Xavier el 2026-10-16, junto al inicio del Checkpoint 20. Checkpoints 21-25 no iniciados.

**CHECKPOINT 19 VALIDADO Y APROBADO — cierre autorizado.**

Nota de inventario del Checkpoint 22 (2026-10-19): se corrige el conteo de RLS para distinguir tablas de datos y catálogos RBAC estáticos. No cambia la entrega ni su aprobación histórica; la comprobación real queda en [la auditoría de seguridad](../SECURITY_AUDIT.md).
