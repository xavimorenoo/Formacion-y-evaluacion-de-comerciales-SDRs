# Checkpoint 20 — Benchmarking

Entrega técnica y validación manual: 2026-10-16. Xavier aprueba el 20, autoriza su cierre con commit y el inicio del 21. El 19 está cerrado en `2c1705d`. Sin despliegue.

## Alcance entregado

**Mis benchmarks** en Entrenamiento ofrece versiones con prácticas propias. Cada versión muestra Intento 1/2/3…, fechas, estado de evaluación y acceso a informe/llamada. **Repetir esta versión** abre el briefing con su UUID sellado y crea una simulación nueva, aunque se haya publicado una versión posterior. También se accede desde briefing, asignaciones, histórico e informe propios.

Evolución específica por serie: Global, SPIN y dimensiones existentes con primera/última/diferencia, gráfico y listado de resultados/fechas. Se separan versión/hash, motor, asistencia, modo coach, modalidad y configuraciones observadas de análisis/evaluación/voz. Las llamadas sin evaluación válida permanecen en el histórico sin score inventado. Una sola observación no calcula diferencias. N/A permanece N/A.

El manager sigue asignando versiones exactas y plazos mediante la gestión existente del 15; el SDR puede repetir y revisar su evolución con independencia de nuevas publicaciones. Una asignación vigente admite múltiples intentos. Los plazos no son un scheduler ni recordatorios automáticos. La nueva vista es propia, también para cuentas manager, y no introduce comparaciones entre personas.

## Decisiones y arquitectura

`BenchmarkScenario` es una proyección de datos existentes, dentro de analytics. Dominio/agregación puros; aplicación sobre `BenchmarkReader`; SQL y HTTP en adaptadores; bootstrap inyecta. SRP separa lectura, autorización y cálculo, ISP mantiene un port acotado y DIP conserva la independencia de frameworks. Sin nuevas dependencias, tablas, permisos, grants o migración. Head `975d1408d700`, 33 tablas totales: 30 con RLS forzada y tres catálogos RBAC estáticos de sólo lectura para runtime.

Se reutilizan el inicio/briefing de la simulación y la validación de evaluaciones existentes. El contrato de informe añade `scenario_version_id` opcional, compatible con copias anteriores. No cambian motor, scoring, rúbrica, proveedores o comportamiento de voz/IA. [ADR-014](../decisions/ADR-014-version-specific-benchmark-progression.md) documenta decisión y alternativas.

La consulta respeta participante propio y tenant explícitos, incluso para managers. Candidate no tiene el permiso ordinario y queda excluido. No devuelve transcript, pain, snapshots, reglas privadas ni audio. Modalidad/perfiles se obtienen de turnos efectivos y metadatos privados ya existentes; CTE de linaje conserva prefijos heredados y descarta ramas abandonadas. No amplía lectura de voz a otros roles.

Histórico paginado de veinte, numeración global estable y series de los cien intentos más recientes; aviso de truncamiento. Catálogo hasta cien versiones con actividad propia; una versión conocida puede abrirse directamente. Contexto de usuario/organización/versión/página en consultas React, rutas diferidas, `gcTime: 0`, HTTP `no-store` y ninguna caché privada PWA. El detalle refresca cada diez segundos y oculta contenido ante error de acceso.

## Verificación

| Comprobación | Resultado |
| --- | --- |
| `npm run check` | PASS; lint/formato, mypy 289 fuentes, TypeScript, 376 backend, 49 frontend y build PWA |
| Frontend final | PASS; lint/formato, TypeScript y PWA 55 recursos / 886,00 KiB |
| `npm run api:types` | PASS |
| `npm run db:check` | PASS; sin drift, head `975d1408d700` |
| Integración específica | PASS; los tres casos nuevos pasan en la suite completa |
| Integración completa | PASS; 73/73 en 462,74 s |
| E2E benchmarking | PASS; 2/2 específicos en 1,8 min, también pasan dentro de la regresión final |
| Regresión E2E final | PASS; 20/20 en 7,9 min, diez en escritorio y diez en móvil |
| `git diff --check` | PASS; inventario de 32 archivos y enlaces locales comprobados |

Dieciocho unidades nuevas cubren evolución cronológica positiva, N/A, ausencia de delta con un intento, versión/hash/asistencia/modelo/prompt y condiciones de ejecución diferentes; excluyen estados incompletos/fallidos/inválidos/coach pendiente. Tres integraciones locales cubren inicio independiente en la versión exacta, evaluación real del workflow con proveedor fake, histórico/catálogo, informe con UUID, aislamiento entre participantes/tenants, Candidate, baja de membresía y modalidad antes/después de rewind.

El histórico expone si queda una intervención de coach por resolver. En ese caso enlaza a **Retomar llamada**, incluso si la llamada terminó; así se puede resolver antes de solicitar el informe. Tipos API regenerados y comprobación completa pasan tras este ajuste. Una ejecución no llegó a iniciarse porque el revisor automático agotó su límite de uso; el reintento pasó por el mismo control y pudo ejecutarse. El formato de ese último enlace se corrigió antes del check completo satisfactorio.

El primer test de revocación utilizaba el ID de perfil donde el fixture devuelve también el de membresía; corregido. El fixture de modalidad inicialmente seleccionaba los últimos turnos del replay bruto; usa ahora `effective_replay` para sembrar la ruta correcta. La consulta ya excluía audio descartado. El primer escritorio E2E agotó cinco segundos durante acceso, con el DOM aún en el frame sin contenido; móvil pasó el recorrido completo. Se alineó la espera de login a quince segundos como en otros E2E, sin sleeps ni reintentos de test. No se afirma una causa de performance concreta.

## QA del frontend

Flujo: login → Entrenamiento → benchmark vacío → briefing v1 → llamada/informe → benchmark → publicar v2 → repetir v1 → comparar dos intentos → tercero asistido separado → archivar → histórico conservado sin repetir.

Windows y Edge con Playwright existente; Browser plugin no disponible. API `http://127.0.0.1:8000`, frontend `http://127.0.0.1:5173`; Supabase/Auth/PostgreSQL y worker locales. Escritorio 1365×900 y Pixel 7 emulado 393×800. Sin dependencias nuevas ni proveedores reales.

| Comprobación renderizada | Resultado |
| --- | --- |
| Identidad y contenido significativo | PASS; título Benchmarking, versión e intentos |
| Overlay | PASS; sin overlay Vite |
| Consola | PASS; sin errores/warnings ni excepciones en el recorrido de benchmarking |
| Responsive y capturas | PASS; diez capturas inspeccionadas, sin overflow horizontal global; tabla y tarjetas accesibles con scroll |
| Interacción | PASS; versión anterior, serie asistida y archivo verificados |

Diez capturas fuera de Git, inspeccionadas visualmente, en `C:/Users/<usuario>/AppData/Local/Temp/pein-checkpoint20-20261016`: `checkpoint-20-{empty,first,progress,assisted,archived}-{desktop,mobile}.png`. Tras inspección se tradujeron nombres internos de métricas y se corrigió el singular de intentos. El gráfico usa orden de intentos, no distancia temporal; fechas y valores exactos están disponibles en el listado desplegable. N/A y fake permanecen explícitos. El detalle oculta también cabecera/CTA cuando la consulta pierde acceso. La regresión pasa sobre esta versión final; las capturas finales de primer intento en escritorio y comparación en móvil se han vuelto a inspeccionar.

Los veinte E2E finales cubren benchmarking, simulación por texto, voz (streaming/confirmación/TTS, micrófono denegado con fallback y participación por duración), selección de candidatos, biblioteca y shell/PWA. Diez recorridos por viewport, sin reintentos de test. Las pruebas de audio usan captura emulada y proveedores fake; no certifican micrófonos físicos ni proveedores externos.

## Comandos de uso y verificación

Desde la raíz, con Docker Desktop disponible:

```powershell
npm run dev:infra
npm run dev
```

Si necesitas cuentas locales por rol: `npm run seed:local`; credenciales sólo en `.cache/demo-accounts.json`, ignorado. Entrar en `http://127.0.0.1:5173/login`, seleccionar organización y abrir Entrenamiento. Sesión en memoria: recargar obliga a entrar otra vez. Los enlaces internos del benchmark se recorren con la sesión vigente.

Para comprobar técnicamente, detener API/frontend de desarrollo antes de E2E y ejecutar integración y navegador por separado:

```powershell
npm run db:check
npm run api:types
npm run check
npm run test:integration
$env:PEIN_E2E_CHANNEL = 'msedge'
npm run test:e2e -- benchmarks.spec.ts text-simulation.spec.ts voice-simulation.spec.ts hiring.spec.ts learning-library.spec.ts shell-pwa.spec.ts
git diff --check
```

## Validación manual

- [ ] Entrar en **Entrenamiento > Mis benchmarks**. Sin prácticas, aparece la orientación para comenzar.
- [ ] Abrir el briefing y **Ver mis intentos de esta versión**. Comenzar desde vacío, terminar llamada y abrir informe para evaluar.
- [ ] Volver con **Ver evolución y repetir esta versión**. Un intento muestra puntuaciones, N/A y ausencia de diferencia.
- [ ] Publicar una versión posterior del mismo escenario. Desde el benchmark anterior, **Repetir esta versión** sigue mostrando el número y briefing anteriores.
- [ ] Completar un segundo intento y comparar Global/SPIN/dimensiones, fechas y enlaces de informes. Diferencia cero es válida; no se fuerza una mejora.
- [ ] Practicar con Coach ON: aparece en una serie asistida separada. Texto, voz y mixto se separan cuando existe cobertura de audio.
- [ ] Si el coach queda pendiente, abrir **Retomar llamada** desde el histórico y resolver su intervención antes del informe.
- [ ] Revisar la muestra y paginación con histórico amplio: números globales, veinte por página y aviso de truncamiento de series.
- [ ] Archivar escenario: se conserva el histórico y desaparece repetir. Restaurarlo permite volver a preparar esa misma versión.
- [ ] Como manager, asignar una versión concreta a SDR con plazo; el SDR accede desde Mis asignaciones y revisa sus propios intentos de esa versión.
- [ ] Candidate no accede; otro participante no ve mis resultados; una membresía revocada pierde acceso. Revisar controles, tabla y scroll en escritorio/móvil.

## Límites

Sólo se agrupan condiciones persistidas observables. No se igualan seed, preguntas, entorno ni latencia; falta trazabilidad histórica completa del proveedor del prospecto y de una política temporal independiente en llamadas antiguas. No se afirma equivalencia experimental completa ni causalidad. Cambiar una versión, asistencia o las configuraciones registradas separa las series. Las series utilizan la muestra reciente de cien y la rúbrica actualmente soportada; resultados incompatibles quedan fuera.

La vista es individual y no crea un calendario de benchmarks, ranking o asignaciones automáticas. Se reutiliza la gestión de versiones/plazos del 15. Mejora de voz/IA aplazada por Xavier; PWA por dispositivo, auditoría exhaustiva, observabilidad/performance y guía completa quedan en 21-25.

## Inventario exacto

12 archivos creados y 20 modificados respecto a `2c1705d`. Sin dependencias nuevas; capturas, logs y auxiliares de QA fuera de Git.

### Creados

- `backend/app/analytics/api/benchmark_routes.py`
- `backend/app/analytics/application/benchmarks.py`
- `backend/app/analytics/domain/benchmarks.py`
- `backend/app/analytics/infrastructure/benchmarks.py`
- `backend/tests/test_benchmarks_domain.py`
- `backend/tests/test_benchmarks_integration.py`
- `docs/checkpoints/CHECKPOINT-20.md`
- `docs/decisions/ADR-014-version-specific-benchmark-progression.md`
- `frontend/e2e/benchmarks.spec.ts`
- `frontend/src/features/benchmarks/BenchmarkPage.tsx`
- `frontend/src/features/benchmarks/api.ts`
- `frontend/src/features/benchmarks/benchmarks.css`

### Modificados

- `README.md`
- `backend/app/bootstrap/application.py`
- `backend/app/bootstrap/authentication.py`
- `backend/app/evaluations/application/report.py`
- `backend/app/evaluations/domain/report.py`
- `backend/app/shared/http/session.py`
- `docs/AI_ARCHITECTURE.md`
- `docs/ARCHITECTURE.md`
- `docs/DATABASE.md`
- `docs/DOMAIN.md`
- `docs/PROGRESS.md`
- `docs/ROADMAP.md`
- `docs/SECURITY.md`
- `frontend/src/app/router.tsx`
- `frontend/src/features/dashboard/AssignedScenarios.tsx`
- `frontend/src/features/dashboard/AttemptHistory.tsx`
- `frontend/src/features/reports/ReportPage.tsx`
- `frontend/src/features/simulations/BriefingPage.tsx`
- `frontend/src/features/simulations/TrainingPage.tsx`
- `frontend/src/shared/api/schema.d.ts`

## Commit propuesto y cierre

```text
feat(training): add benchmark scenario progression
```

Cierre y commit del 20 autorizados por Xavier el 2026-10-16 tras validación manual, junto al inicio del 21. Checkpoints 22-25 no iniciados.

**CHECKPOINT 20 VALIDADO Y APROBADO — cierre autorizado.**

Nota de inventario del Checkpoint 22 (2026-10-19): se corrige el conteo de RLS para distinguir tablas de datos y catálogos RBAC estáticos. No cambia la entrega ni su aprobación histórica; la comprobación real queda en [la auditoría de seguridad](../SECURITY_AUDIT.md).
