# CI/CD de Pein

Fecha: 2026-10-26. Checkpoint 24 revisado y publicado con autorización de Xavier. Workflow: [Pein CI](../.github/workflows/ci.yml); [resultados por SHA](https://github.com/xavimorenoo/Formacion-y-evaluacion-de-comerciales-SDRs/actions/workflows/ci.yml). El historial de verificación y correcciones está en [Checkpoint 24](checkpoints/CHECKPOINT-24.md). El checkpoint 23 se cerró en `00ad1c3` con aprobación de Xavier y comprobación de su base validada.

## Ejecución

GitHub Actions ejecuta el workflow en pull requests, pushes a `main` y lanzamiento manual `workflow_dispatch`. No se filtran rutas: un cambio de docs, configuración o migración sigue recibiendo los mismos checks. La concurrencia cancela ejecuciones anteriores del mismo workflow/ref. Se necesita un runner GitHub-hosted `ubuntu-24.04` con Docker/Compose y acceso a registros públicos; cada job usa un entorno separado.

| Job estable | Controles |
| --- | --- |
| Backend quality | uv sync locked; Ruff lint/formato, mypy y suite no integration |
| Frontend quality | npm ci; sintaxis de task scripts, tests del escáner/secretos e historial, ESLint/Prettier, TypeScript, Vitest y build |
| Integration and E2E | Contrato OpenAPI sin drift; arranque Supabase/PostgreSQL/Auth/Storage + Redis/worker; migraciones Alembic, schema check, suite integration, E2E completa y PWA compilada |
| Worker container build | Dockerfile existente con imágenes/uv fijados por digest; build local y comprobación de imports como no root sin red |

Integración/E2E espera a backend y frontend. Sus fases se ejecutan en secuencia para no compartir los puertos de API/Vite entre suites. Un fallo detiene las fases siguientes; la limpieza de servicios se intenta también al fallar o cancelar el arranque. No se borra ni se reinicia una base remota ni se publican imágenes. El runner temporal descarta sus volúmenes al terminar; `infra:down` conserva volúmenes cuando se usa en desarrollo.

Playwright usa un worker, sin reintentos, `forbidOnly` al detectar CI y plazo global de 20 minutos para aplicación / cinco para PWA. Las aserciones reactivas esperan hasta 15 segundos en CI: la verificación local midió una respuesta de equipo válida de 5,4 segundos y una secuencia de lectura/autenticación WebSocket que superó el límite previo de cinco. Las condiciones comprobadas no cambian; el límite no es una garantía de latencia del producto. Los plazos de paso/job dejan margen para cierre y diagnóstico. Fuera de CI se conservan cinco segundos por aserción y ausencia de plazo global. CI fija `PEIN_E2E_CHANNEL=chromium` para usar Chromium completo de la versión Playwright del lockfile; `PEIN_E2E_CHANNEL=msedge` permite verificar localmente con Edge instalado. Los layouts iOS/tablet siguen siendo emulación Chromium, no WebKit o dispositivos físicos.

El primer run Ubuntu encontró una ruta Windows fija en el fixture SDR y una limitación del headless shell: `getUserMedia` devolvía `NotSupportedError`. El fixture resuelve `uv` como el task runner (override, binario local por plataforma o PATH), con lock obligatorio. La reproducción con Playwright 1.63.0 en Linux confirma que Chromium completo graba usando el dispositivo simulado, mientras el shell falla antes de abrir el canal de voz. Se conserva captura nativa, MediaRecorder, WebSocket y todas las aserciones; no se mockea la voz para acomodar CI. [Playwright documenta la diferencia entre ambos modos](https://playwright.dev/docs/browsers#chromium-new-headless-mode).

El siguiente run aprobó E2E completo y detectó en PWA una salida real del contador de caracteres de 0,796875 px en móvil Linux. El textarea inline dejaba un espacio de línea bajo su caja. Se cambia su display a block para anclar el contador dentro del campo; se conserva la aserción geométrica estricta. La reproducción Linux pasa en escritorio, Pixel 7, iPhone 13 e iPad Mini sin ampliar tolerancias ni cambiar reglas de negocio.

## Versiones y cadena de suministro

Node se lee de `.node-version` (22.19.0); npm 11.19.1 coincide con `packageManager`; Python 3.12.14 y uv 0.12.11 se fijan explícitamente. `npm ci` y `uv sync --locked` impiden resolver versiones nuevas. El CLI Supabase 2.117.0 procede del lockfile del proyecto; no se instala un CLI global flotante. No cambian dependencias o locks en esta fase.

| Acción | Versión revisada | SHA completo |
| --- | --- | --- |
| actions/checkout | v7.0.1 | `3d3c42e5aac5ba805825da76410c181273ba90b1` |
| actions/setup-node | v7.1.0 | `949feb2413d6458794dcd2491c4babbbce0c15c1` |
| astral-sh/setup-uv | v10.3.0 | `1c37ad07a6a961277cf70c0d37d6f313000f5884` |

Se comprobaron releases y metadatos oficiales el 2026-10-20. Actualizar un pin requiere revisar sus cambios, confirmar el SHA del repositorio oficial, cambiar comentario/SHA juntos y repetir validación. Las caches contienen descargas públicas npm/uv y se vinculan a los locks; no contienen `.env`, datos SQL, estado autenticado o grabaciones. Los directorios `.cache/npm` y `.cache/uv` coinciden con los del task runner.

## Permisos y datos

`GITHUB_TOKEN` sólo tiene `contents: read`. Checkout no persiste credenciales. No se usan `pull_request_target`, despliegues, OIDC, publicación de paquetes/imágenes ni runners compartidos autogestionados. El código de un PR se ejecuta en su runner temporal sin secretos productivos. El permiso/confirmación de GitHub para contribuciones desde forks permanece a cargo de la configuración del repositorio.

Todos los proveedores LLM/STT/TTS están fijados a fake en CI. El stack genera sus propias credenciales locales y los tests usan cuentas ficticias de `example.test`. No se requieren secrets del repositorio, proyecto Supabase cloud, tokens de proveedor o registry logins. El schema de negocio sigue bajo Alembic; no se crea una segunda historia de migraciones Supabase.

No se suben automáticamente logs, `.env`, capturas, trazas, HTML reports o volcados de base de datos como artifacts. Los resultados y fallos están en la consola del job; cualquier ampliación futura de artifacts debe revisar contenido y retención. Los puertos expuestos por Supabase pertenecen al runner temporal; siguen vigentes los límites de red de [infra](../infra/README.md) para el desarrollo local.

## Reproducción local

Con los requisitos/versiones de [README](../README.md), Docker Desktop activo y desde la raíz, PowerShell:

```powershell
$env:CI='true'
$env:PEIN_LLM_PROVIDER='fake'
$env:PEIN_STT_PROVIDER='fake'
$env:PEIN_TTS_PROVIDER='fake'
npm run setup
npm run check
npm run api:types
git diff --exit-code -- frontend/src/shared/api/schema.d.ts
npm run dev:infra
npm run db:check
npm run test:integration
$env:PEIN_E2E_CHANNEL='msedge' # Omitir para Chromium instalado por Playwright.
npm run test:e2e
npm run test:pwa
docker build --file infra/worker.Dockerfile --tag pein-worker:ci .
```

Para instalar el navegador fijado en un runner Linux nuevo: `npm exec --workspace frontend -- playwright install --with-deps chromium`. Las suites levantan/cerran su API y servidor web; no debe haber otra instancia ocupando 8000/5173/4173. En desarrollo, detener servicios con `npm run infra:down` sólo cuando se haya terminado de usarlos; no ejecutar limpieza de una instancia ajena. No sustituir estas pruebas por el proveedor real.

El workflow puede revisarse con `actionlint .github/workflows/ci.yml`. La validación local del 24 usa actionlint 1.7.12 oficial, con checksum verificado antes de ejecutar; no se añade como dependencia de producto. En Windows no se dispone de ShellCheck/pyflakes: esa pasada de actionlint comprueba sintaxis, expresiones, jobs y configuración de Actions, sin anunciar análisis adicional de shell.

## Activación y límites de la entrega

Los archivos locales no ejecutan GitHub Actions hasta publicarse en el repositorio. Antes de dar por validado el runner remoto, revisar los cuatro jobs de una ejecución real del SHA publicado. Un resultado local no se presenta como un run remoto verde. No se hace push, se cambia la protección de ramas o se consume GitHub Actions desde este checkpoint sin publicar la entrega aprobada.

Como configuración posterior del repositorio, pueden requerirse los cuatro checks estables para integrar una PR y exigir revisión. No se modifica esa configuración automáticamente. Las cuotas, políticas organizativas de acciones permitidas y acceso de red del runner pueden bloquear descargas; revisarlas si aparece un fallo de instalación.

La guía completa de instalación, uso y administración y la revisión productiva permanecen en el 25. Los 171 WARN de advisors del 23 siguen inventariados en [Observabilidad](OBSERVABILITY.md#advisors-locales-y-trabajo-pendiente); CI no los transforma en una auditoría sin avisos ni cambia autorización/RLS para hacer pasar tests.

Fuentes: [seguridad de Actions](https://docs.github.com/en/actions/reference/security/secure-use), [checkout v7.0.1](https://github.com/actions/checkout/releases/tag/v7.0.1), [setup-node v7.1.0](https://github.com/actions/setup-node/releases/tag/v7.1.0), [setup-uv v10.3.0](https://github.com/astral-sh/setup-uv/releases/tag/v10.3.0), [Playwright CI](https://playwright.dev/docs/ci), [Supabase local](https://supabase.com/docs/guides/local-development/cli/testing-and-linting).
