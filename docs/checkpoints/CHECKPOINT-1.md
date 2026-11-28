# Checkpoint 1 — Bootstrap del monorepo

Fecha: 2026-09-09. Implementación y verificaciones completadas; validado por Xavier, que autoriza el commit y el Checkpoint 2. Este registro conserva el alcance y las comprobaciones de la entrega del Checkpoint 1.

## Alcance entregado

Estructura backend/frontend/docs/infra, FastAPI, React y TypeScript estricto con Vite. Herramientas de calidad, lockfiles, configuración de ejemplo, task runner y documentación de arranque. La pantalla consulta realmente FastAPI y permite comprobar de nuevo su estado.

- `GET /health`: HTTP 200 y estado `ok` cuando el proceso responde.
- `GET /ready`: HTTP 200 al completar el arranque; HTTP 503 si alguna comprobación devuelve que no está lista. En esta fase solo se comprueba la aplicación.
- Las respuestas de salud usan `Cache-Control: no-store` y `X-Request-ID`.
- UI con carga, conexión, error de red, backend no preparado y reintento; página para rutas desconocidas.
- La consulta limita la espera a cinco segundos y valida el JSON con Zod. Un fallo de reintento no conserva visualmente un éxito obsoleto.

No se implementa dominio. Las conexiones con base de datos y Redis, las credenciales, las migraciones y el worker corresponden al siguiente checkpoint.

## Revisión de arquitectura y decisiones

La [arquitectura](../ARCHITECTURE.md#aplicación-de-clean-architecture-y-solid-en-el-checkpoint-1) documenta la evidencia de cada principio SOLID. `CheckReadiness` solo importa la biblioteca estándar y recibe comprobaciones mediante `ReadinessProbe`. FastAPI/Pydantic se limitan a presentación/configuración; `create_app` es el punto de composición explícito. Los tests sustituyen una comprobación para verificar que disponibilidad y proceso vivo son conceptos distintos.

La funcionalidad de salud es transversal y pequeña, por lo que se agrupa en `shared/health` con responsabilidades separadas por archivo. Los futuros módulos de negocio seguirán la estructura de capas aprobada cuando exista lógica que ubicar en ellas. No se han creado repositorios genéricos, contenedores globales ni directorios vacíos.

En frontend, TanStack Query gestiona el estado de API. Schema, función HTTP, hook, componente y página están separados. Router y providers pertenecen a `app`. CSS mínimo permite revisar el bootstrap en móvil; Tailwind, componentes del producto y PWA se incorporarán en el Checkpoint 4. Zod ya se necesita para validar el contrato; React Hook Form se añadirá con el primer formulario.

Un runner Node permite usar los mismos comandos npm desde PowerShell. Las dependencias Python se resuelven con uv y las de frontend con un solo workspace npm. Los temporales y cachés de uv quedan bajo `.cache`, excluida de Git; los resultados E2E y las capturas de revisión quedan fuera del repositorio. No se almacenan secretos ni rutas personales en el código de la aplicación.

## Archivos exactos

Respecto a la entrega del Checkpoint 0: **59 creados, 9 modificados, 4 documentos sin cambios**. El inventario total del proyecto excluyendo `.git`, dependencias, cachés y build contiene 72 archivos. Git todavía muestra como nuevos los documentos del Checkpoint 0, porque no se han realizado commits.

Modificados:

| Archivo | Cambio |
| --- | --- |
| `README.md` | Arranque, configuración, comandos, arquitectura y navegación documental actuales |
| `docs/ARCHITECTURE.md` | Aceptación, estado implementado y correspondencia Clean Architecture/SOLID con el código |
| `docs/ROADMAP.md` | Estado de los Checkpoints 0 y 1 |
| `docs/PROGRESS.md` | Resultado actual y enlace al registro histórico |
| `docs/decisions/ADR-001-modular-monolith.md` | Estado aceptado en el Checkpoint 0 |
| `docs/decisions/ADR-002-supabase.md` | Estado aceptado en el Checkpoint 0 |
| `docs/decisions/ADR-003-ai-provider-abstraction.md` | Estado aceptado en el Checkpoint 0 |
| `docs/decisions/ADR-004-redis-jobs.md` | Estado aceptado en el Checkpoint 0 |
| `docs/decisions/ADR-005-sealed-scenarios-and-rewind.md` | Estado aceptado en el Checkpoint 0 |

Creados, rutas completas desde la raíz del repositorio:

```text
.editorconfig
.env.example
.gitattributes
.gitignore
.node-version
.npmrc
package.json
package-lock.json
scripts/tasks.mjs
backend/.python-version
backend/pyproject.toml
backend/uv.lock
backend/app/__init__.py
backend/app/bootstrap/__init__.py
backend/app/bootstrap/application.py
backend/app/bootstrap/logging.py
backend/app/bootstrap/settings.py
backend/app/shared/__init__.py
backend/app/shared/health/__init__.py
backend/app/shared/health/api.py
backend/app/shared/health/application_probe.py
backend/app/shared/health/readiness.py
backend/app/shared/http/__init__.py
backend/app/shared/http/request_context.py
backend/tests/__init__.py
backend/tests/conftest.py
backend/tests/test_health_api.py
backend/tests/test_readiness.py
backend/tests/test_settings.py
frontend/.prettierignore
frontend/.prettierrc.json
frontend/package.json
frontend/index.html
frontend/public/favicon.svg
frontend/tsconfig.json
frontend/eslint.config.js
frontend/vite.config.ts
frontend/vitest.config.ts
frontend/playwright.config.ts
frontend/e2e/bootstrap.spec.ts
frontend/src/main.tsx
frontend/src/vite-env.d.ts
frontend/src/app/App.tsx
frontend/src/app/query-client.ts
frontend/src/app/router.tsx
frontend/src/pages/StatusPage.tsx
frontend/src/pages/NotFoundPage.tsx
frontend/src/features/backend-status/schema.ts
frontend/src/features/backend-status/api.ts
frontend/src/features/backend-status/api.test.ts
frontend/src/features/backend-status/use-backend-status.ts
frontend/src/features/backend-status/BackendStatus.tsx
frontend/src/features/backend-status/BackendStatus.test.tsx
frontend/src/shared/config/environment.ts
frontend/src/shared/styles/base.css
frontend/src/test/setup.ts
infra/README.md
docs/checkpoints/CHECKPOINT-0.md
docs/checkpoints/CHECKPOINT-1.md
```

`docs/DOMAIN.md`, `docs/DATABASE.md`, `docs/AI_ARCHITECTURE.md` y `docs/SECURITY.md` conservan el contenido del Checkpoint 0.

## Verificaciones ejecutadas

| Comando o comprobación | Resultado observado |
| --- | --- |
| `npm run setup`, ejecutado mediante npm 11.19.1 local | PASS: `uv sync --locked` resuelve 31 paquetes y comprueba 30 instalados; `npm ci` instala 267 y audita 269 |
| Auditoría npm incluida en instalación | 0 vulnerabilidades notificadas en este lockfile a fecha de la entrega |
| `npm run check` | PASS, exit 0 |
| Ruff check | PASS |
| Ruff format --check | 17 archivos correctamente formateados |
| ESLint | PASS con cero warnings |
| Prettier --check | PASS |
| mypy strict | PASS, 17 archivos Python |
| TypeScript strict, noEmit | PASS |
| pytest | 13 tests pasan |
| Vitest + Testing Library | 9 tests pasan en 2 archivos |
| Vite build | PASS; JS 399,56 kB, 124,35 kB gzip; CSS 2,63 kB |
| `PEIN_E2E_CHANNEL=msedge`, `npm run test:e2e` | 6 tests pasan con API real, 3 flujos por perfil |
| `npm run dev` | API y Vite arrancan conjuntamente en loopback, puertos 8000 y 5173 |
| Parada con Ctrl+C y nuevo arranque | Ambos puertos quedan libres y el arranque conjunto vuelve a funcionar |
| Playwright visual y teclado | Escritorio 1365×900 y Pixel 7 emulado 412×839; foco visible, botón activable por teclado y sin desbordamiento horizontal |
| Consola del navegador | Sin errores en el flujo normal después de corregir el favicon; fallo de red esperado únicamente al inyectar la desconexión |
| Revisión de capturas | Estado conectado en ambos tamaños y error móvil legibles, sin recortes ni superposiciones |
| Comprobación después del favicon | Formato y build repetidos con éxito; revisión real del navegador sin el 404 |
| Auditoría documental temporal | PASS: 72 archivos, 16 documentos UTF-8, 44 enlaces locales y anclas válidos; inventario exacto y 26 checkpoints |
| Coherencia de lockfiles | Manifests frontend y engines de la raíz coinciden con `package-lock.json` |
| `git -c core.excludesFile= -c core.autocrlf=false diff --check` | PASS, exit 0; el comprobador documental también incluye los documentos nuevos |

Los tests backend cubren vida del proceso, disponibilidad antes/durante/después del arranque, dependencia inyectada no disponible, request IDs, CORS explícito, OpenAPI y configuración. Los tests frontend cubren contrato y HTTP, timeout, carga, recuperación, fallo de actualización y dependencia no preparada. E2E verifica conexión/actualización con FastAPI, error de conexión/recuperación y retorno desde una ruta desconocida.

## Incidencias resueltas y límites conocidos

- El aislamiento del entorno impedía a esbuild leer un directorio ascendente. Se ejecutaron los comandos locales de compilación y navegador con permisos suficientes. Una caché generada de pytest tenía permisos incompatibles entre ejecuciones: se eliminó únicamente esa caché dentro del workspace y la comprobación completa pasó, manteniendo las advertencias de pytest como errores.
- npm 10 falló al actualizar dependencias con `edgesOut`. Se utilizó npm 11.19.1 sin modificar la instalación global, y se verificó después `npm ci` con los lockfiles. ESLint y Vitest se actualizaron a versiones compatibles; la auditoría final no informa vulnerabilidades.
- El navegador integrado de Codex falló dos veces al cargar su runtime interno. La alternativa fue Playwright con Edge instalado y un perfil temporal aislado. Se inspeccionaron las capturas generadas fuera del repositorio.
- Faltaba un favicon y producía un 404 de consola. Se añadió `frontend/public/favicon.svg` y su referencia HTML; la revisión visual pasó después de la corrección.
- Rollup emite dos avisos sobre comentarios de optimización `@__PURE__` de Zod 4.5.4. Elimina esas anotaciones y completa el build. No se han ocultado warnings ni alterado dependencias en `node_modules` para silenciarlos.

La evidencia de este checkpoint no certifica todavía Safari/iOS, dispositivos físicos, instalación PWA, aislamiento multiempresa, persistencia ni comportamiento del motor. Esos controles permanecen en las fases definidas en el roadmap.

## Comandos para validación manual

En este workspace ya se instalaron las dependencias. Para otras instalaciones, seguir los requisitos y `npm run setup` del [README](../../README.md).

Desde la raíz, arrancar ambos servicios:

```powershell
npm run dev
```

Abrir [Pein](http://127.0.0.1:5173), [health](http://127.0.0.1:8000/health), [ready](http://127.0.0.1:8000/ready) y [OpenAPI](http://127.0.0.1:8000/docs). En otra terminal:

```powershell
npm run check
$env:PEIN_E2E_CHANNEL = 'msedge'
npm run test:e2e
Invoke-RestMethod -Uri http://127.0.0.1:8000/health
Invoke-RestMethod -Uri http://127.0.0.1:8000/ready
```

Para probar una desconexión real, detener el arranque conjunto con Ctrl+C. Abrir dos terminales y ejecutar por separado:

```powershell
npm run dev:backend
```

```powershell
npm run dev:frontend
```

Dejar abierta la página. Detener solo la terminal de backend con Ctrl+C y pulsar «Volver a comprobar». Debe aparecer el error de conexión. Volver a ejecutar `npm run dev:backend` y pulsar el botón otra vez: debe recuperar «Backend conectado». Al terminar, Ctrl+C en ambas terminales.

## Checklist manual

- [ ] Arrancar la app y verificar «Backend conectado».
- [ ] Pulsar «Volver a comprobar» y comprobar que cambia la hora de la última comprobación.
- [ ] Abrir `/health` y `/ready`: HTTP 200, checks de aplicación y sin afirmaciones de conectividad a base de datos.
- [ ] Detener/reiniciar solo el backend y comprobar error y recuperación.
- [ ] Revisar la pantalla en escritorio y en una anchura móvil; comprobar que no aparece scroll horizontal.
- [ ] Usar Tab y Enter para comprobar foco visible y funcionamiento del botón.
- [ ] Abrir una ruta desconocida y usar «Volver al inicio».
- [ ] Ejecutar `npm run check` y los E2E con Edge.
- [ ] Revisar la separación de responsabilidades en backend y frontend y la explicación SOLID.
- [ ] Validar el Checkpoint 1 antes de autorizar el 2.

## Commit recomendado, no ejecutado

```text
chore: bootstrap backend frontend and development tooling
```

No se ha realizado ningún commit, despliegue ni avance al Checkpoint 2. El estado activo se mantiene en [PROGRESS](../PROGRESS.md).
