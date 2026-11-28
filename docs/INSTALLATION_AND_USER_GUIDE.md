# Pein — Instalación, uso y administración

Revisión: 2026-11-01, checkpoint 25. Manual de la aplicación implementada; no implica que exista un servicio público desplegado. El [informe de preparación](PRODUCTION_READINESS.md) contiene pruebas, límites y condiciones de lanzamiento.

## 1. Qué instala cada persona

El operador instala API FastAPI, PostgreSQL con Supabase Auth/Storage, Redis, worker y frontend estático. El usuario abre la URL del servicio y opcionalmente instala la PWA. Un administrador de organización gestiona su equipo dentro de Pein; `SuperAdmin` es un rol de plataforma distinto y no concede acceso general a conversaciones privadas.

## 2. Instalación local desde cero

Requisitos: Git, Docker Desktop arrancado con contenedores Linux/Compose, Node 22.19.0, npm 11.19.1 y uv 0.12.11. Python 3.12.14 se obtiene mediante uv. Las versiones y dependencias están fijadas en `.node-version`, `backend/.python-version`, `package.json`, `package-lock.json` y `backend/uv.lock`. Reservar los puertos de la tabla siguiente. No reutilizar una carpeta con credenciales de otro entorno.

```powershell
git clone https://github.com/xavimorenoo/Formacion-y-evaluacion-de-comerciales-SDRs.git pein
Set-Location pein
node --version
npm --version
uv --version
docker info --format '{{.OSType}}'
npm run setup
npm run dev:infra
npm run infra:status
npm run db:check
npm run dev
```

Si npm tiene otra versión, ejecutar `npx --yes npm@11.19.1 run setup` en lugar de `npm run setup`. Si uv no está en PATH, definir `PEIN_UV_EXECUTABLE` con la ruta absoluta del ejecutable. En Windows también se reconoce `.tools/uv/bin/uv.exe`. La primera ejecución descarga paquetes e imágenes y puede tardar varios minutos.

En Windows con carpetas sincronizadas, un error de enlaces/OneDrive de uv puede resolverse definiendo `$env:UV_LINK_MODE='copy'` antes de `setup`. Si la instalación Python administrada contiene enlaces rotos, seleccionar una carpeta nueva escribible mediante `$env:UV_PYTHON_INSTALL_DIR=Join-Path $env:LOCALAPPDATA 'Pein/python'` y `$env:UV_PYTHON='3.12.14'`. No cambiar dependencias mientras se ejecutan tests o la API; detener esos procesos propios antes de reinstalar paquetes. El simulacro final usó copia de archivos y una carpeta Python nueva.

`setup` instala dependencias bloqueadas. `dev:infra` genera `infra/.env.local`, crea roles limitados y el esquema de migraciones, arranca Supabase, aplica Alembic y espera a Redis/worker. No hace falta copiar `.env.example` para el modo local predeterminado. Para cambiar ajustes, copiarlo a `.env`, manteniendo fuera de Git cualquier secreto. La precedencia es: variables del proceso, `.env`, `infra/.env.local`, valores predeterminados. No copiar DSN vacíos del ejemplo encima de las credenciales generadas.

| Servicio local | Dirección |
| --- | --- |
| Pein | http://127.0.0.1:5173 |
| API / liveness / readiness | http://127.0.0.1:8000/docs · `/health` · `/ready` |
| Supabase Auth/API | http://127.0.0.1:15421 |
| Studio / correo de confirmación Mailpit | http://127.0.0.1:15423 · http://127.0.0.1:15424 |
| PostgreSQL / Redis | `127.0.0.1:15432` · `127.0.0.1:16379` |

Usar siempre el mismo origen al registrar, confirmar y acceder. `localhost` y `127.0.0.1` son orígenes distintos. Ctrl+C detiene API/Vite; `npm run infra:down` detiene únicamente la infraestructura Pein y conserva los volúmenes. `npm run dev:infra` vuelve a arrancarla. No ejecutar resets ni borrar volúmenes para actualizar.

El stack local es para desarrollo: se ha observado que Supabase publica puertos en `0.0.0.0`/IPv6 pese al ajuste de red Docker. Mantenerlo en un equipo/red de desarrollo con acceso controlado; no exponer Studio, Mailpit, PostgreSQL, Redis ni la red de desarrollo a Internet. El arranque avisa de este comportamiento.

## 3. Primer acceso y primer administrador

1. Abrir `/login`, seleccionar crear cuenta e introducir correo y contraseña. En local, abrir Mailpit y seguir el enlace de confirmación del mensaje correspondiente.
2. Continuar en la pestaña que abre el enlace: la confirmación puede iniciar la sesión automáticamente. Si aparece el acceso, iniciar sesión; después abrir **Mi espacio** (`/app/account`). El perfil se crea al acceder a la API; el UUID se muestra en **Identificador para unirme a un equipo**. Es el UUID de perfil Pein, distinto del identificador Auth. Recargar la pestaña requiere volver a entrar porque la sesión permanece en memoria.
3. En **Crear una organización**, escribir nombre y slug en minúsculas con guiones. El creador recibe `OrganizationAdmin` en esa organización.
4. Para el administrador de plataforma local, ejecutar desde otra terminal:

```powershell
npm run admin:local -- grant-superadmin UUID_DEL_PERFIL
# Para revocar ese acceso:
npm run admin:local -- revoke-superadmin UUID_DEL_PERFIL
```

Sustituir el marcador por un UUID real, sin comillas angulares. El comando exige perfil activo, cuenta confirmada y el contenedor local `supabase_db_pein-local`. No sirve para un servicio remoto. Volver a entrar/actualizar los datos de la cuenta para ver el panel. Conservar al menos un administrador de organización activo; las reglas impiden retirar el último.

Para una demo local, con API e infraestructura iniciadas:

```powershell
npm run seed:local
```

Crea/reutiliza Acme Sales y Norte Sales y seis cuentas con contraseñas aleatorias: administrador, responsable, formador, comercial, candidato y administrador de la otra empresa. Las credenciales se guardan exclusivamente en `.cache/demo-accounts.json`, ignorado por Git. Leerlas sólo en el equipo autorizado; no publicarlas, pegarlas en tickets ni usarlas en producción. La semilla es idempotente y cierra sus sesiones de preparación.

## 4. Uso cotidiano por perfil

Todos los perfiles acceden con correo confirmado y seleccionan su organización desde **Mi espacio**. La sesión permanece sólo en memoria: recargar o cerrar la pestaña obliga a iniciar sesión de nuevo. Guardar el enlace de una llamada permite recuperar sus turnos persistidos después de autenticarse. Cerrar sesión al terminar en un equipo compartido.

| Perfil | Recorrido disponible |
| --- | --- |
| Comercial (`SDR`) | **Entrenamiento** → escenario publicado → preparar hipótesis → iniciar llamada → texto o voz → finalizar → informe propio; histórico, asignaciones y progreso por versión en benchmarks. |
| Responsable (`SalesManager`) | Crear/editar escenarios; revisar y publicar versiones; consultar equipo e informes autorizados; crear/cancelar asignaciones; preparar selección; publicar/retirar replays y confirmar momentos. |
| Formador (`Coach`) | Prácticas propias y recursos de aprendizaje; consultar miembros del equipo y proponer momentos para revisión. No hereda informes de equipo ni administración de miembros. |
| Administrador (`OrganizationAdmin`) | Operaciones de responsable y gestión de nombre, miembros, roles y acceso activo en **Mi espacio**. Consulta metadatos por los endpoints autorizados de observabilidad. |
| Candidato (`Candidate`) | Abrir enlace de invitación, entrar con el correo verificado destinatario y reclamar la batería. Completar sus dos o tres pruebas, un intento por prueba y sin coach. Resultados sólo si el responsable los ha compartido y toda la batería está terminada. |
| Plataforma (`SuperAdmin`) | **Mi espacio → Soporte de plataforma**: consultar datos básicos de una organización por UUID. Acceso auditado; no sustituye la pertenencia ni los permisos de negocio. |

### Administrar un equipo

El compañero se registra/confirma y comparte su UUID de perfil. En **Mi espacio**, seleccionar organización y añadirlo en el panel de miembros, escogiendo roles. **Editar acceso** permite cambiar roles o desactivar la membresía. `Candidate` es exclusivo de otros roles en esa organización. Un administrador de organización no puede conceder `SuperAdmin`.

Para selección, crear una invitación vinculada a un correo y a dos o tres versiones publicadas. Caducidad máxima: 30 días. Entregar el enlace al destinatario por el canal previsto por la organización; la aplicación no envía automáticamente esa invitación. El token se usa una vez y no permite entrar con otro correo. Revocar la invitación retira su acceso asociado.

### Escenarios, llamada e informe

En **Escenarios**, completar brief/persona/hechos/SPIN/grafo/objeciones y validar el borrador. **Publicar versión** es una acción explícita; las versiones publicadas son inmutables. El generador IA produce un borrador revisable, nunca publica. Las asignaciones y benchmarks conservan la versión concreta.

En una práctica, `Enter` envía texto y `Shift+Enter` introduce una línea. El modo fake se identifica como respuestas simuladas. Revisar transcripción antes de confirmar un turno de voz; conceder micrófono cuando el navegador lo solicite. Silenciar/cancelar y volver a texto si no hay permiso, falla STT/TTS o no hay dispositivo. Se transmiten bloques al terminar la captura; no es una conversación de voz full duplex. No se conserva audio en Storage.

El coach ofrece intervenciones y rewind cuando el modo lo permite. Un rewind crea una rama y preserva la anterior. **Finalizar llamada** conserva el transcript y permite solicitar/consultar la evaluación durable. El informe muestra evidencias, SPIN y condiciones del intento. Comparar benchmarks de la misma versión y condiciones; no interpretar métricas simuladas como validación clínica o de contratación automatizada.

### Recuperación y problemas de acceso

Comprobar correo confirmado, origen correcto y organización seleccionada. La baja de membresía o revocación de sesión impide nuevas operaciones incluso con la página abierta. Si se pierde la contraseña, contactar con el operador del servicio para recuperación asistida, previa verificación de identidad mediante su procedimiento de soporte.

Esta versión no contiene **Olvidé mi contraseña**, cambio de contraseña ni callback de enlaces `type=recovery`. No enviar un enlace de recuperación esperando que `/login` lo complete. El operador debe gestionar la cuenta mediante Supabase Auth en un canal administrativo protegido, sin modificar hashes SQL ni dar claves administrativas al navegador; configurar y probar ese procedimiento antes de admitir usuarios reales. Si se exige recuperación autoservicio, desarrollarla y probarla como trabajo posterior. En desarrollo, recuperar acceso de una cuenta de prueba desde Studio o crear otra cuenta; no sustituir contraseñas de usuarios sin autorización.

## 5. Instalar la PWA y actualizarla

Abrir `/install` desde Pein. Desktop Chrome/Edge y Android compatibles pueden ofrecer **Instalar** en el navegador o en la aplicación. En iPhone/iPad Safari: **Compartir → Añadir a pantalla de inicio**. En producción hacen falta HTTPS y un navegador compatible. Emulación Chromium no equivale a prueba física iOS/Android.

La PWA conserva recursos públicos del shell; llamadas, informes, tokens, respuestas privadas y audio no se guardan para trabajar offline. Sin conexión se ofrece una pantalla informativa y reintento. No iniciar prácticas ni cambios de administración sin red. Si aparece una actualización, terminar/guardar el trabajo, cerrar la sesión y aceptarla; al recargar hay que autenticarse de nuevo. Ante una instalación dañada, cerrar pestañas, desinstalar la PWA/borrar datos del sitio sólo después de conservar cualquier trabajo pendiente y volver a abrir la URL.

## 6. Preparar un servidor de producción

Es una receta de componentes; no existe un despliegue cloud certificado ni una configuración universal de proveedor. No ejecutar `dev:infra`, semillas, Vite dev ni scripts `*:local` sobre producción. Usar una release aprobada, procesos supervisados, red privada para DB/Redis/worker y un proxy HTTPS con WebSocket. El operador debe verificar en staging que su Supabase permite las concesiones limitadas sobre `auth.sessions` usadas por Pein; no se ha comprobado esa capacidad en un proyecto cloud.

### Base de datos y primer administrador remoto

PostgreSQL 17 con los esquemas Auth/Storage de Supabase y roles `anon`, `authenticated`, `service_role` debe existir antes de migrar Pein. Usar una conexión directa administrativa en una terminal privada; no el Data API ni una clave `service_role` como identidad SQL. Crear tres roles de login `pein_migrator`, `pein_runtime`, `pein_worker`, todos `NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS`. Dar `CONNECT` sobre la base `postgres` a los tres y `CREATE` sobre esa base sólo a `pein_migrator`. Establecer contraseñas distintas desde el gestor de secretos/entrada interactiva de psql (`\password`), nunca en un comando guardado en historial.

Conectar como `pein_migrator`, crear `pein_meta` y revocar acceso a `PUBLIC`, `anon`, `authenticated`, `service_role`. Como propietario autorizado de Auth, aplicar [infra/pein-auth-access.sql](../infra/pein-auth-access.sql): concede únicamente referencias al ID de usuario y lectura de tres columnas de la sesión actual. Revisar el script en staging antes de ejecutarlo; si el hosting no permite esos grants/política, detener el lanzamiento y resolver esa integración. No ampliar acceso a todas las tablas Auth.

Inyectar `PEIN_MIGRATION_DATABASE_URL` sólo en la tarea de migración y ejecutar desde `backend`:

```sh
uv sync --locked --no-dev
uv run --locked --no-dev python -m alembic upgrade head
uv run --locked --no-dev python -m alembic current
uv run --locked --no-dev python -m alembic check
```

El head del 25 es `c7e8b4d2a190`. Alembic crea/gestiona sólo `pein` y `pein_meta`, 34 tablas de negocio: 31 con FORCE RLS y tres catálogos RBAC de lectura. No crear una segunda historia de migraciones Supabase ni modificar revisiones ya aplicadas.

Para conceder `SuperAdmin` remoto, registrar/confirmar la cuenta y acceder una vez a Pein. En una sesión SQL administrativa restringida, comprobar que el UUID de **perfil** existe/está activo y su Auth está confirmado; insertar idempotentemente `(user_id, 'SuperAdmin')` en `pein.platform_user_roles`, siguiendo la validación de [admin-local.mjs](../scripts/admin-local.mjs). Registrar quién autoriza y ejecuta la operación, verificar el panel y retirar esa conexión privilegiada. No dar ese rol por correo sin comprobar el perfil ni incluir la credencial administrativa en la API. La revocación elimina exclusivamente esa asignación.

### Configuración de procesos

| Variable | Uso y comprobación |
| --- | --- |
| `PEIN_ENVIRONMENT=production` | Exige Redis compartido y orígenes CORS HTTPS explícitos. |
| `PEIN_DATABASE_URL` | API: `postgresql+psycopg://` del rol runtime. TLS verificado según proveedor. |
| `PEIN_MIGRATION_DATABASE_URL` | Sólo migraciones/retención autorizada; no montar en API/worker. |
| `PEIN_WORKER_DATABASE_URL` | Sólo worker; rol SQL limitado independiente. |
| `PEIN_REDIS_URL` | API/worker, instancia privada autenticada; TLS `rediss://` si procede. |
| `PEIN_SUPABASE_URL` / `PEIN_SUPABASE_PUBLISHABLE_KEY` | Auth HTTPS accesible también desde navegador, clave pública/anon, nunca secret/service role. |
| `PEIN_CORS_ORIGINS` | Array JSON de orígenes HTTPS exactos, p.ej. `["https://pein.example.com"]`. |
| `VITE_API_BASE_URL=/api` | Única ruta pública del frontend; el proxy debe enviar `/api/...` al backend quitando `/api`. |
| `PEIN_LLM_PROVIDER`, `PEIN_STT_PROVIDER`, `PEIN_TTS_PROVIDER` | `fake` para QA o `compatible` con base URL HTTPS, modelo y secreto correspondiente. Revisar `.env.example` y [AI_ARCHITECTURE](AI_ARCHITECTURE.md). |

Configurar SMTP real, Site URL y redirect URLs `/login` en Auth; comprobar correo de confirmación y el procedimiento de recuperación asistida. Las claves de proveedores, DSN y contraseñas van en secretos del servidor. No usar variables `VITE_*` para secretos. API y worker deben recibir la misma configuración LLM de evaluación. El fake predeterminado no prueba un proveedor real.

Desde `backend`, con el entorno inyectado, iniciar bajo supervisor y usuario sin privilegios:

```sh
uv run --locked --no-dev python -m uvicorn app.bootstrap.application:create_app --factory --host 127.0.0.1 --port 8000 --no-access-log --no-proxy-headers --ws-max-size 65536 --ws-max-queue 8
uv run --locked --no-dev python -m dramatiq app.bootstrap.worker --processes 1 --threads 2 --queues pein-system pein-evaluations
```

Son dos procesos supervisados separados; la primera orden permanece en primer plano. La dirección loopback supone proxy en el mismo host. Para otra topología usar interfaz privada/contenedor sin publicar directamente la API. La imagen `infra/worker.Dockerfile` es otra opción para el worker, construida sin secretos. No activar `--reload`. Mantener `--no-proxy-headers` salvo configurar y probar una lista concreta de proxies de confianza.

Construir el frontend con `npm run build` y publicar el contenido de `frontend/dist` mediante el servidor estático del hosting. Resolver rutas SPA a `index.html`, sin interceptar `/api` ni sustituir errores API con HTML. Proxyear HTTP y WebSocket al backend, permitir Upgrade y timeouts acordes con las llamadas. Dar `no-cache` a `index.html`, `sw.js` y manifiesto; recursos con hash pueden usar caché immutable. Definir y probar CSP/headers en ese hosting, HTTPS y `nosniff`, siguiendo [SECURITY](SECURITY.md) y la política de caché [PWA](PWA.md). El servidor de desarrollo no certifica esa configuración. Comprobar que el proxy conserva `no-store` en respuestas privadas. `vite preview` sirve para QA local, no es el servidor productivo.

### Actualizaciones

Guardar copia verificable y revisar cambios de esquema/configuración. Probar la nueva release en staging, instalar locks, aplicar migraciones una vez con el rol migrator, comprobar `db:check`, desplegar API/worker compatibles y frontend, comprobar `/ready`, login, llamada e informe. La revisión del 25 confirma que `downgrade base` falla en una revisión histórica por dependencias entre políticas RLS y tablas; no es un procedimiento soportado de recuperación. La nueva revisión sí pasa downgrade a su padre y reaplicación. Ante un fallo, volver a binarios compatibles o restaurar la copia en un entorno nuevo y verificarla antes del cambio de tráfico. No ejecutar downgrade automático ni modificar revisiones históricas ya aplicadas para un despliegue.

## 7. Copias y restauración

Respaldar base completa (incluye `auth`, `storage` y metadatos Pein), roles sin contraseñas, objetos de Storage por separado y secretos/configuración cifrados. Definir propietario, cifrado, retención, copia externa, RPO/RTO y simulacros antes de lanzar. Redis/AOF no sustituye la copia SQL: las evaluaciones tienen estado/leases durables y el despachador puede reencolarlas. No restaurar sesiones o trabajos antiguos en producción sin revisar su caducidad y efecto.

Ejemplo de copia **local**, ejecutado con acceso administrativo. Los ficheros contienen datos privados; `.cache` está ignorado pero no cifra ni constituye un destino externo:

```powershell
New-Item -ItemType Directory -Path .cache/backup -Force | Out-Null
docker exec supabase_db_pein-local pg_dump -U supabase_admin -d postgres --format=custom --file=/tmp/pein-backup.dump
docker exec supabase_db_pein-local pg_dumpall -U supabase_admin --roles-only --no-role-passwords --file=/tmp/pein-roles.sql
docker cp supabase_db_pein-local:/tmp/pein-backup.dump .cache/backup/pein-backup.dump
docker cp supabase_db_pein-local:/tmp/pein-roles.sql .cache/backup/pein-roles.sql
docker exec supabase_db_pein-local psql -U supabase_admin -d postgres -Atc 'SELECT pg_get_userbyid(datdba), datacl FROM pg_database WHERE datname=current_database()' > .cache/backup/database-access.txt
Get-FileHash .cache/backup/pein-backup.dump -Algorithm SHA256
```

Comprobar el código de salida **de cada comando** antes de continuar. No canalizar el archivo binario por PowerShell. Usar nombres fechados/versionados para no sobrescribir la última copia correcta. En remoto, utilizar las herramientas equivalentes del proveedor con conexión privada y credenciales del vault; no dar los permisos de backup a runtime.

El dump sin `--create` no recrea las concesiones del objeto **base de datos**. Conservar el inventario de owner/ACL y reaplicar los grants aprobados antes de volver a migrar. Para Pein en una base `postgres`, con los tres roles limitados ya restaurados, la provisión mínima comprobada es `GRANT CONNECT ON DATABASE postgres TO pein_migrator, pein_runtime, pein_worker; GRANT CREATE ON DATABASE postgres TO pein_migrator;`. Runtime y worker no deben recibir CREATE. El simulacro de migración desde cero comprobó esta concesión por separado; no asumir que restaurar tablas y roles la incluye.

Para restaurar, preparar una base/instancia **nueva y aislada**, misma versión mayor y extensiones compatibles, sin tráfico, correos ni proveedores externos. Inventariar roles existentes y revisar el SQL de roles: no recrear los que ya instala Supabase; restaurar los atributos y roles propios y restablecer sus contraseñas desde el vault. Copiar el archivo al destino y ejecutar allí `pg_restore -U OPERADOR -d postgres --clean --if-exists --exit-on-error /ruta/pein-backup.dump`. `--clean` sólo se permite en ese destino vacío/aislado comprobado; nunca apuntarlo a la base de trabajo. Restaurar objetos de Storage con su backend/S3 y comprobar hashes y lectura privada autorizada. Un backup SQL conserva únicamente los metadatos de esos archivos.

Verificar: head Alembic, recuentos de tablas/datos/Auth, extensiones, propietarios/grants, FORCE RLS, cinco guards invoker y ausencia de lectura con runtime sin tenant. Probar login con credenciales controladas, autorización entre organizaciones y un archivo privado antes de promover la restauración. Conservar acta del simulacro y tiempo medido; un listado `pg_restore --list` no demuestra recuperación. [Resultado del simulacro del 25](PRODUCTION_READINESS.md#copias-y-recuperación).

## 8. Salud, mantenimiento y diagnóstico

| Síntoma | Comprobación y actuación |
| --- | --- |
| No arranca | Docker Linux disponible, puertos libres, uv en PATH/ruta configurada, versiones y espacio. Leer el primer error, sin compartir `.env`. |
| `/health` 200, `/ready` 503 | El proceso vive pero DB/Redis no están listos. Revisar red privada, secretos, roles, migraciones y TLS; no enviar tráfico hasta recuperar readiness. |
| No llega confirmación | Mailpit en local; SMTP/redirects y logs del proveedor Auth en remoto. No desactivar confirmación para ocultar el fallo. |
| Login correcto sin datos/403 | Organización activa, membresía/roles vigentes y UUID de perfil. Revisar auditoría; no ampliar permisos SQL. |
| Evaluación pendiente/fallida | Salud del worker, Redis, configuración LLM y estado durable. Revisar intentos/lease y código de error; no borrar resultados ni duplicar solicitudes a ciegas. |
| Voz no disponible | HTTPS/localhost, permiso/dispositivo de entrada, formato compatible y configuración STT/TTS. Continuar por texto. |
| PWA antigua/desconectada | `/install`, conexión, aviso de actualización y caché pública. Completar trabajo antes de recargar. |
| Error de migración | Guardar error saneado, comprobar usuario migrator, owner Auth y head. Corregir en staging; no resetear volúmenes. |

Supervisar readiness API, heartbeat/round trip del worker, latencia/errores, jobs/leases y capacidad DB/Redis. [OBSERVABILITY](OBSERVABILITY.md) describe endpoints autorizados y retención. La poda de `ai_runs` es manual/schedulada por el operador: `npm run telemetry:prune -- --organization-id UUID` sólo cuenta; añadir `--apply` elimina hasta 1000 metadatos anteriores a 30 días por ejecución. Requiere conexión migrator, no elimina conversaciones. Definir retención de negocio y auditoría por separado.

## 9. Comprobaciones de una instalación

En una base de prueba, ejecutar `npm run check`, `npm run db:check`, `npm run test:integration`, `npm run test:e2e` y `npm run test:pwa`. Las suites crean y eliminan sus datos de prueba; no ejecutarlas contra producción. Para navegador Edge local, definir `PEIN_E2E_CHANNEL=msedge`; en Linux CI se instala Chromium completo con Playwright. [CHECKPOINT-25](checkpoints/CHECKPOINT-25.md) recoge los resultados de esta entrega.

Si la máquina Windows alcanza el límite global de veinte minutos usado con `CI=true`, dividir los proyectos con `npm exec --workspace frontend -- playwright test --project=desktop` y después `npm exec --workspace frontend -- playwright test --project=mobile`. Esto conserva los tests y sus aserciones; no necesita cambiar el workflow ni activar retries. Registrar qué casos terminaron y repetir los no ejecutados, sin presentar un comando interrumpido como una suite completa verde.

Antes de abrir el servicio a usuarios: confirmar registro/correo/login/logout, primer administrador, permisos de cada perfil, separación entre dos organizaciones, llamada/informe, restauración aislada y permisos de micrófono/PWA en los dispositivos reales objetivo. Los pendientes de hosting/proveedores/carga/dispositivos y recuperación asistida están explícitos en el informe final; no son pasos ya certificados por ejecutar este manual.

Validación delegada de cierre, 2026-11-01: se ha recorrido registro → enlace real de Mailpit → entrada → organización y perfil administrador → grant SuperAdmin → consulta de soporte en la interfaz → revoke → nuevo login/logout. Se corrigió la validación UUID del campo de soporte y se verificaron formato inválido/UUID real, sin errores de consola. Las cuentas de prueba se eliminaron. Esto valida el recorrido local; el entorno final necesita repetir los checks de lanzamiento anteriores.
