# Checkpoint 2 — Supabase, PostgreSQL y Redis

Implementación: 2026-09-10. Revisión final completada: 2026-09-12. Validado por Xavier, que autoriza su commit y el Checkpoint 3; la limitación de red sigue documentada más abajo. Checkpoints 0 y 1 confirmados en `00b348d`. Este registro conserva las verificaciones de la entrega, sin despliegue.

## Implementado

Entorno local con un comando, `npm run dev:infra`: Supabase CLI fijado, PostgreSQL, Auth, Storage, Studio y correo local; Redis autenticado con AOF; worker Dramatiq en Linux; conexión async SQLAlchemy y migración Alembic inicial. El arranque genera credenciales privadas una sola vez, aprovisiona roles limitados, aplica migraciones y espera los healthchecks.

`GET /health` informa de que FastAPI responde. `GET /ready` comprueba aplicación, PostgreSQL y Redis, devuelve 503 si alguna dependencia falla y recupera 200 cuando vuelve a estar disponible. Los checks se ejecutan concurrentemente con timeout individual, sin exponer URLs ni contraseñas. La pantalla de desarrollo mantiene carga, error, reintento y estado real e indica el alcance del Checkpoint 2.

`npm run infra:verify` escribe datos técnicos con UUID en PostgreSQL, Redis y un bucket privado, recrea únicamente los contenedores de Pein, comprueba persistencia, ejecuta integración y verifica consumo real de una tarea del worker. Finalmente elimina solo los datos de ese UUID. Los volúmenes permanecen intactos.

No hay entidades de negocio, pantallas de acceso, organizaciones, permisos multiempresa, simulaciones ni IA. Auth y Storage están disponibles como infraestructura; su integración funcional se implementará en los checkpoints correspondientes.

## Arquitectura y decisiones

- `CheckReadiness` y `ReadinessProbe` no se modifican. El caso de uso sigue dependiendo solo de contratos propios y de la biblioteca estándar. Los adaptadores SQLAlchemy/Redis se conectan desde composición.
- `BoundedProbe` concentra timeout y degradación explícita de disponibilidad; registra el nombre de la dependencia y conserva cancelaciones. Configuración, recursos, API, conexiones, migraciones y worker tienen responsabilidades separadas.
- `pein_runtime` sirve la API sin privilegios administrativos ni BYPASSRLS. `pein_migrator` aplica Alembic con credencial independiente. El aprovisionamiento valida destino y roles locales antes de abrir conexiones.
- La revisión `a4fca9b1eb7d` crea el schema privado `pein`, sin tablas de negocio. El historial está en `pein_meta`. Autogenerate excluye los schemas de Supabase; estos siguen bajo control del CLI.
- El worker tiene usuario Linux sin privilegios, un actor técnico async, dos reintentos y confirmación con TTL. La persistencia durable de jobs e idempotencia de negocio se reservan para el Checkpoint 12.
- Se usan puertos 15421, 15432, 15423, 15424 y 16379 porque Windows reservaba el rango original. No se modificaron las exclusiones del sistema ni otros proyectos Docker.
- La configuración privada se genera en `infra/.env.local`, excluida de Git y del contexto Docker. Las imágenes propias se fijan por digest; Supabase CLI y dependencias se fijan mediante lockfiles.

La correspondencia con Clean Architecture y SOLID está explicada en [ARCHITECTURE](../ARCHITECTURE.md#aplicación-de-clean-architecture-y-solid-en-el-checkpoint-2). La operación y los límites de permisos se detallan en [infra/README](../../infra/README.md).

## Archivos exactos

Respecto a `00b348d`: **29 archivos creados y 17 modificados**, sin eliminaciones. El proyecto pasa de 72 a 101 archivos versionables, excluyendo dependencias, configuración privada, cachés y build.

### Creados

```text
.dockerignore
backend/alembic.ini
backend/app/bootstrap/async_runtime.py
backend/app/bootstrap/infrastructure.py
backend/app/bootstrap/provision_local.py
backend/app/bootstrap/worker.py
backend/app/bootstrap/worker_health.py
backend/app/shared/health/bounded_probe.py
backend/app/shared/health/database_probe.py
backend/app/shared/health/redis_probe.py
backend/app/shared/jobs/__init__.py
backend/app/shared/jobs/worker_probe.py
backend/app/shared/persistence/__init__.py
backend/app/shared/persistence/database.py
backend/app/shared/persistence/metadata.py
backend/migrations/README
backend/migrations/env.py
backend/migrations/script.py.mako
backend/migrations/versions/a4fca9b1eb7d_initialize_private_schema.py
backend/tests/infra_probe.py
backend/tests/test_bounded_readiness.py
backend/tests/test_local_infrastructure.py
docs/checkpoints/CHECKPOINT-2.md
infra/compose.yaml
infra/supabase/.gitignore
infra/supabase/config.toml
infra/worker.Dockerfile
scripts/infra.mjs
scripts/local-network.mjs
```

### Modificados

```text
.env.example
README.md
backend/app/bootstrap/application.py
backend/app/bootstrap/settings.py
backend/pyproject.toml
backend/tests/conftest.py
backend/uv.lock
docs/ARCHITECTURE.md
docs/DATABASE.md
docs/PROGRESS.md
docs/ROADMAP.md
frontend/src/features/backend-status/BackendStatus.tsx
frontend/src/pages/StatusPage.tsx
infra/README.md
package-lock.json
package.json
scripts/tasks.mjs
```

## Verificaciones ejecutadas

| Comprobación | Resultado observado |
| --- | --- |
| `npm run dev:infra` | PASS: roles, migración inicial, servicios y worker saludables; repetición idempotente |
| `npm run check`, 2026-09-12 | PASS: lint, formato, mypy estricto en 35 archivos, TypeScript, 17 tests backend, 9 frontend y build |
| `npm run test:integration` | PASS: 4 tests reales de disponibilidad, sesiones independientes, privilegios, migración, Auth, Storage y Studio |
| `npm run db:check` | PASS: ninguna operación nueva detectada por Alembic |
| `npm run infra:verify` | PASS: fila SQL, clave Redis y archivo privado conservados tras recrear contenedores; lectura pública rechazada; integración, actor y limpieza correctos |
| Caída real de Redis y recuperación | PASS: `/health` mantiene 200, `/ready` cambia 200 → 503 → 200 sin reiniciar FastAPI |
| Playwright con Edge | PASS: 6 E2E en escritorio 1365×900 y Pixel 7 emulado 412×839; conexión, reintento, recuperación y navegación |
| Build del worker | PASS: Python 3.12.14, uv locked, sin dependencias de desarrollo y usuario 10001 |
| Enlace de red | Limitación reproducida: Docker Desktop publica Supabase en todas las interfaces pese a la opción localhost; el runner detecta y avisa |
| Inventario, enlaces y secretos | PASS: 101 archivos, 17 documentos, 52 enlaces locales válidos, inventario idéntico a Git y ninguna credencial local generada en archivos versionables |

La revisión visual del 2026-09-12 confirma la pantalla y el botón de reintento real en 1365×900 y 412×839: sin errores de consola, pantalla vacía, overlays de fallo ni desbordamiento horizontal. Las capturas `checkpoint2-desktop.png` y `checkpoint2-mobile.png` y el script de comprobación se guardan fuera del repositorio. Los tests de persistencia usan recursos técnicos temporales; no dejan entidades futuras ni datos de prueba en el schema `pein`.

## Validación manual

Desde la raíz, con Docker Desktop arrancado en modo Linux y una red de desarrollo de confianza:

```powershell
npm run dev:infra
npm run infra:status
npm run dev
```

En otra terminal:

```powershell
npm run check
npm run db:check
npm run test:integration
npm run infra:verify
$env:PEIN_E2E_CHANNEL = 'msedge'
npm run test:e2e
```

- [ ] Abrir [Pein](http://127.0.0.1:5173), ver «Backend conectado» y usar «Volver a comprobar».
- [ ] Abrir [ready](http://127.0.0.1:8000/ready): aplicación, PostgreSQL y Redis deben indicar `true`.
- [ ] Abrir [Studio](http://127.0.0.1:15423) y [Mailpit](http://127.0.0.1:15424).
- [ ] Confirmar que `db:check`, integración y `infra:verify` terminan correctamente.
- [ ] Detener Redis con el comando siguiente, comprobar `/health` 200 y `/ready` 503, restaurarlo y volver a comprobar 200.
- [ ] Revisar y aceptar el alcance y las limitaciones de este checkpoint antes del commit y del Checkpoint 3.

```powershell
docker compose --project-name pein-local --env-file infra/.env.local -f infra/compose.yaml stop redis
docker compose --project-name pein-local --env-file infra/.env.local -f infra/compose.yaml up -d --wait redis
```

Para terminar, Ctrl+C en la terminal de `dev` y `npm run infra:down`. Los datos persisten para el siguiente arranque. `infra:verify` provoca una breve indisponibilidad deliberada de Pein mientras recrea sus contenedores. Al cerrar esta entrega se han detenido los servicios de prueba conservando los volúmenes.

## Problemas y deuda conocida

1. **Aislamiento de red local no certificado en Docker Desktop 4.90.0 / Engine 29.7.2.** Supabase se publica en `0.0.0.0` y `::` aunque su red configura localhost. El comportamiento se reprodujo fuera de Supabase. El runner lo detecta; utilizar solo una red de confianza y detener los servicios al acabar. Antes de usar una red no confiable debe corregirse y verificarse el enlace. No se han cambiado reglas globales del equipo. [Detalles](../../infra/README.md#red-local).
2. El build conserva dos avisos de Rollup sobre comentarios de optimización de Zod 4.5.4. No impiden el build. Playwright también informa del conflicto de variables de color del entorno; no es un error de aplicación.
3. El navegador integrado de Codex falla al iniciar por `MODULE_NOT_FOUND` de su `kernel.js`. Se usa el flujo Playwright/Edge requerido por la especificación. La emulación móvil no certifica dispositivos físicos ni Safari/iOS.
4. RLS multiempresa, autenticación funcional, backups de producción, recuperación de jobs de negocio, TLS y despliegue no forman parte de esta fase. Un AOF local y volúmenes persistentes no sustituyen backups de producción.

## Commit recomendado

Después de la validación manual y con autorización explícita, revisar el inventario y ejecutar:

```powershell
git add .dockerignore .env.example README.md backend docs frontend/src/features/backend-status/BackendStatus.tsx frontend/src/pages/StatusPage.tsx infra package.json package-lock.json scripts
git diff --cached --stat
git commit -m "chore(infra): add local Supabase PostgreSQL and Redis stack"
```

No se ha ejecutado este commit. El siguiente checkpoint es Identity + Organizations + RBAC y requiere autorización de Xavier.
