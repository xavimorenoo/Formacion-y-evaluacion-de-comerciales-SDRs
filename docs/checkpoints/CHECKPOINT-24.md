# Checkpoint 24 — CI/CD

Entrega local: 2026-10-20. Verificación repetida y publicación autorizada por Xavier el 2026-10-26. Cierre técnico delegado y aprobado el 2026-10-31, sobre `474acc4`; Xavier autoriza iniciar el 25. Base de la entrega: `00ad1c3`.

## Entrega

Workflow GitHub Actions de cuatro jobs: calidad backend, calidad frontend, integración/E2E/PWA y build de la imagen existente del worker. Acciones por SHA, runtimes/locks fijados, token de lectura y entorno efímero sin secretos productivos. Los comandos existentes conservan su comportamiento; Playwright añade rechazo de test.only y plazos globales bajo CI.

Diseño, operación, reproducción y límites en [CI/CD](../CI_CD.md) y [ADR-018](../decisions/ADR-018-readonly-ci-and-local-stack-isolation.md). No hay cambios en el dominio, motor, puntuación, voz/IA, tablas, migraciones o dependencias. Instalación completa/uso/admin sigue en el 25.

## Verificación

La siguiente tabla recoge la entrega local del 2026-10-20. Los runs remotos y correcciones del 26 se distinguen en su sección, sin convertir un resultado local en un resultado GitHub.

| Comprobación | Evidencia local |
| --- | --- |
| Workflow | actionlint 1.7.12 PASS, checksum oficial verificado; en Windows sin ShellCheck/pyflakes |
| `npm run check` con CI=true | PASS: Ruff/formato, mypy 317 fuentes, TypeScript, 420 backend, 62 frontend, cuatro del escáner y build PWA de 64 recursos / 905,78 KiB |
| Backend Linux aislado | PASS: Python 3.12.14, Ruff/formato, mypy 317 fuentes y 420 backend; tests sin red como usuario no root |
| Contenedor worker | PASS: build del Dockerfile existente e imports no root sin red; imagen local, sin push |
| Stack/contrato/schema | PASS: arranque idempotente local, OpenAPI generado sin diff y Alembic sin drift; datos/secretos locales conservados |
| Integración completa | PASS: 86/86 contra PostgreSQL/Auth/Redis/worker reales, providers fake; sin navegador concurrente |
| Aplicación E2E completa | PASS: 50/50 en 14 archivos, escritorio y Pixel 7, CI=true y canal Edge local |
| PWA compilada | PASS: 8/8, escritorio/Android/iOS/tablet emulados en Chromium/Edge |
| Secretos/alcance/enlaces | Escáner snapshot/historial sin hallazgos; inventario exacto y huella del código final sin dependencias, locks o esquema nuevos |

El primer typecheck detectó undefined en el plazo global opcional de Playwright bajo exactOptionalPropertyTypes. Se usa cero fuera de CI, conservando el comportamiento previo, y la repetición completa pasa. Una primera pasada E2E se detuvo tras detectar tres límites de espera de cinco segundos: dos en la conexión inicial y uno en la carga del equipo. La telemetría confirmó respuestas correctas (equipo: 5,4 segundos) y autenticaciones WebSocket completas. Se fijan 15 segundos por aserción reactiva en CI y se repite la suite completa; fuera de CI se conservan cinco. Los tests mantienen sus condiciones funcionales y plazos individuales; no se introducen reintentos ni cambios de producto. No es una prueba ni una garantía de latencia.

Se ejecutan las suites equivalentes con CI=true en Windows/Edge y se añade una pasada backend Linux dentro de un contenedor temporal. La imagen auxiliar con dependencias de desarrollo y su Dockerfile sólo existen como auxiliares locales ignorados; la imagen del worker entregada conserva dependencias de producción. El stack local existente se reutiliza sin reset o limpieza de servicios ajenos.

**La preparación local no equivale a un run GitHub Actions remoto validado.** El workflow necesita publicarse para comprobar descargas, permisos y runner Ubuntu GitHub-hosted. Xavier autorizó expresamente el push al repositorio confirmado el 2026-10-26. No se cambian protecciones de rama ni se despliega. Los resultados del SHA publicado se consultan en [Pein CI](https://github.com/xavimorenoo/Formacion-y-evaluacion-de-comerciales-SDRs/actions/workflows/ci.yml).

## Revalidación y autorización del 2026-10-26

Se confirma `origin`: `https://github.com/xavimorenoo/Formacion-y-evaluacion-de-comerciales-SDRs.git`, rama `main`, y se comunica a Xavier antes del push. Autoriza verificar/corregir el 24 y publicar todos los commits pendientes antes de comenzar el 25.

PASS: huella de los tres archivos de configuración idéntica a la entrega del 20; actionlint repetido; `npm run check` con `CI=true` repetido (420 backend, 62 frontend, cuatro tests del escáner, lint/formato/tipos y build). La integración 86/86, E2E 50/50 y PWA 8/8 anteriores corresponden al mismo código y configuración; no se anuncian como nuevas ejecuciones del 26. Logs locales ignorados: `.cache/checkpoint24-revalidation-20261026.log`. El pipeline remoto ejecuta de nuevo todas las suites y debe revisarse antes de dar la CI por validada.

El [primer run real](https://github.com/xavimorenoo/Formacion-y-evaluacion-de-comerciales-SDRs/actions/runs/40302389441), sobre `ffaafef`, aprobó backend (420), frontend (62), contenedor e integración (86), pero E2E terminó con 44 PASS/6 FAIL. Dos fallos correspondían a una ruta fija `uv.exe` del fixture SDR y cuatro a captura de micrófono no soportada por el headless shell. La limpieza remota se ejecutó correctamente; PWA quedó sin ejecutar en ese run.

Corrección acotada: fixture SDR con resolución `uv` por plataforma/override/PATH y `--locked`; CI fija canal `chromium` completo. Reproducción Linux aislada, sin red ni secretos montados, con Playwright 1.63.0: shell falla en `getUserMedia` con `NotSupportedError`; Chromium completo genera chunks de audio nativos. Imagen de diagnóstico `mcr.microsoft.com/playwright:v1.63.0-noble`, digest `sha256:eff16c30e6f3f4af0a03fa4b706120d5e9b0891c344a27d64559aff5900a4a27`. Este ajuste conserva producto y dependencias, todos los tests, captura nativa y cero reintentos.

Tras corregir: lint, formato, TypeScript, actionlint y escáner sin hallazgos; ocho E2E focalizados (dashboard SDR y voz, escritorio/móvil) PASS en 2,9 minutos, sin reintentos. Logs `.cache/checkpoint24-focused-20261026.log`; capturas fuera de Git en `C:/Users/<usuario>/AppData/Local/Temp/pein-checkpoint24-fix-20261026/`.

El [segundo run](https://github.com/xavimorenoo/Formacion-y-evaluacion-de-comerciales-SDRs/actions/runs/40306113753), sobre `8cad348`, aprueba 420 backend, 62 frontend, contenedor, 86 integración y 50/50 E2E. PWA termina con 6 PASS/2 FAIL: el contador del textarea sobresale 0,796875 px en Android/iPhone emulados sobre Linux. Se reproduce con el CSS real en Chromium/Linux aislado; display block en el textarea elimina el espacio de línea y lo contiene con 7 px de margen móvil (9 px en escritorio/tablet). Se mantiene la aserción estricta original. El ajuste es una línea de CSS, sin cambios de motor, voz/IA, API, puntuación, esquema o dependencias.

La CI completa se ejecuta también para esta corrección. El resultado vigente debe comprobarse en los cuatro jobs del SHA de main en [Pein CI](https://github.com/xavimorenoo/Formacion-y-evaluacion-de-comerciales-SDRs/actions/workflows/ci.yml), incluyendo PWA y limpieza; este documento conserva la evidencia histórica por versión.

Validación local del ajuste CSS: lint/formato y build con TypeScript PASS; 64 recursos PWA / 905,79 KiB; PWA compilada 8/8 PASS en 2,1 minutos, conservando las aserciones de contención, updates, offline y exclusión de caché privada. Capturas Android/iPhone inspeccionadas con el contador dentro del campo. Log `.cache/checkpoint24-pwa-fixed-20261026.log`; capturas fuera de Git en `C:/Users/<usuario>/AppData/Local/Temp/pein-checkpoint24-pwa-fix-20261026/`. Los cuatro viewports de la reproducción Linux también quedan contenidos sin desbordamiento horizontal.

## QA de regresión

Recorrido: login/cuenta/organización → escenarios y generación fake → llamada texto/voz/coach → evaluación/dashboards → selección/biblioteca/benchmark. PWA: instalación → offline público → recuperación; actualización conserva llamada/borrador y no sirve fallback/caché privada para API.

Entorno local: http://127.0.0.1:5173 y PWA compilada http://127.0.0.1:4173; Browser plugin not available, se usa Playwright ya instalado con msedge. Escritorio 1365×900 y Pixel 7 412×839; PWA añade iPhone 13 390×664 e iPad Mini 768×1024. Son layouts emulados en Chromium, sin afirmar WebKit o instalación física.

| Comprobación | Resultado |
| --- | --- |
| Identidad de página | PASS: rutas/títulos y pantallas de estado/login/app/offline esperados |
| Contenido visible | PASS: contenido, controles y estados de llamada reales, sin página vacía |
| Overlay | PASS: sin overlay de framework en las superficies comprobadas |
| Consola | PASS en los flujos instrumentados; denegaciones/red offline de casos negativos son intencionadas; NO_COLOR/FORCE_COLOR pertenece al runner |
| Capturas | PASS: escritorio/móvil y llamada/offline PWA inspeccionados, sin desbordamiento horizontal |
| Interacción | PASS: 50 E2E y ocho PWA completos, incluyendo controles y transiciones reales |

Capturas fuera de Git: C:/Users/<usuario>/AppData/Local/Temp/pein-checkpoint24-20261020/ y C:/Users/<usuario>/AppData/Local/Temp/pein-checkpoint24-pwa-20261020/. Los nombres de fases anteriores pertenecen a las suites reutilizadas, no a evidencia antigua. Logs y auxiliares en .cache/checkpoint24-*, ignorados por Git.

Comandos: npm run check; npm run api:types y git diff del contrato; npm run dev:infra; npm run db:check; npm run test:integration; npm run test:e2e; npm run test:pwa --workspace frontend tras build final; docker build del worker e imports sin red. Workflow y [guía](../CI_CD.md) contienen los comandos exactos del runner Linux.

Sin proveedor pagado, WebKit/dispositivos físicos, pruebas de carga o hosting. Se mantienen los 171 WARN/0 ERROR del advisor registrados en el 23; no hay cambios de RLS, migraciones, motor, puntuación o calidad de voz/IA. La guía completa de instalación/uso/admin y revisión productiva siguen en el 25.

## Validación de Xavier — delegada al agente el 2026-10-31

- [x] Revisados triggers, cuatro jobs, versiones, token de lectura y ausencia de despliegue/publicación de imágenes; actionlint repetido: PASS.
- [x] Huella de las cinco fuentes finales idéntica a la validada. `npm run infra:status`: PASS; Redis y worker healthy. El aviso de enlace de Supabase ya inventariado se conserva para el 25.
- [x] [Run real 40310724830](https://github.com/xavimorenoo/Formacion-y-evaluacion-de-comerciales-SDRs/actions/runs/40310724830), SHA `474acc410b90a4725d697b4c2db9b2d32f435b4e`: conclusión success, cuatro jobs success. 420 backend, 62 frontend, 86 integración, 50 E2E y ocho PWA, sin reintentos. Estado reconsultado el 31.
- [x] Pendientes productivos y guía completa trasladados expresamente al checkpoint 25, autorizado por Xavier.

La protección de rama era opcional, no un criterio de cierre. Lectura del 31: API de main informa protected=false; la consulta de rulesets devuelve 403 y no se atribuye a ella ninguna conclusión sobre reglas no accesibles. No se cambia la política del repositorio. Activar checks requeridos y revisión obligatoria sigue siendo una decisión opcional de su administrador.

## Inventario

4 archivos creados y 12 modificados respecto a `00ad1c3`. Sin cambios de dependencias/locks, reglas de negocio, esquema o migraciones; se incluye el ajuste CSS de contención del contador. Logs, capturas, herramientas y Dockerfile temporal de validación fuera de Git.

### Creados

- `.github/workflows/ci.yml`
- `docs/CI_CD.md`
- `docs/checkpoints/CHECKPOINT-24.md`
- `docs/decisions/ADR-018-readonly-ci-and-local-stack-isolation.md`

### Modificados

- `README.md`
- `docs/AI_ARCHITECTURE.md`
- `docs/ARCHITECTURE.md`
- `docs/DATABASE.md`
- `docs/DOMAIN.md`
- `docs/PROGRESS.md`
- `docs/ROADMAP.md`
- `docs/SECURITY.md`
- `frontend/e2e/sdr-dashboard.spec.ts`
- `frontend/playwright.config.ts`
- `frontend/playwright.pwa.config.ts`
- `frontend/src/shared/styles/base.css`

## Commit propuesto

```text
ci: add automated quality and build pipelines
```

Commits y push del 24: `ffaafef`, `8cad348` y `474acc4`, publicados en origin/main. Xavier aprueba su cierre técnico delegado e inicio del 25 el 2026-10-31.

CHECKPOINT 24 CERRADO — validado localmente y en GitHub, revisión manual delegada completada y aprobada por Xavier el 2026-10-31. Checkpoint 25 autorizado.
