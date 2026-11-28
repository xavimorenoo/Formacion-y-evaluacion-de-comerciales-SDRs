# Infraestructura local

Este documento describe el entorno de desarrollo. El empaquetado para Windows con Tailscale está en [hp/compose.yaml](hp/compose.yaml). Consulta los pasos del servidor en el [README principal](../README.md#despliegue-con-tailscale-serve). Ejecuta el aprovisionamiento de esta guía únicamente en desarrollo.

Guía completa de servidor, usuarios, administradores y recuperación: [INSTALLATION_AND_USER_GUIDE](../docs/INSTALLATION_AND_USER_GUIDE.md). Revisión final y condiciones antes de producción: [PRODUCTION_READINESS](../docs/PRODUCTION_READINESS.md). Estos comandos locales no despliegan un servicio cloud.

Supabase CLI 2.117.0 administra PostgreSQL 17, Auth, Storage, Studio, PostgREST, Kong, postgres-meta y Mailpit. Docker Compose añade Redis 7.4 con AOF y el worker Dramatiq. No hay un segundo PostgreSQL ni un proyecto cloud vinculado. Realtime, Edge Runtime, Analytics, pooler y servicios vectoriales permanecen desactivados.

## Operación

Desde la raíz, con Docker Desktop en modo Linux:

```powershell
npm run dev:infra
npm run infra:status
npm run dev
```

Detener API y Vite con Ctrl+C. En otra terminal, `npm run infra:down` detiene únicamente el proyecto `pein-local`; conserva los volúmenes de PostgreSQL, Storage y Redis. `npm run dev:infra` recupera esos datos y reaplica de forma idempotente las migraciones pendientes. No usar opciones globales de parada, `--no-backup` ni `down -v` para el trabajo habitual.

| Servicio | Puerto del host |
| --- | --- |
| Supabase API | 15421 |
| PostgreSQL | 15432 |
| Studio | 15423 |
| Mailpit | 15424 |
| Shadow DB, reservado sin servicio activo | 15420 |
| Redis | 16379 |

Los puertos originales 54321–54324 estaban reservados por Windows. Se eligieron puertos libres sin modificar las exclusiones del sistema. Si otro equipo presenta un conflicto, actualizar coherentemente `supabase/config.toml`, `compose.yaml`, `scripts/infra.mjs`, la validación de aprovisionamiento, las URLs privadas y las pruebas de integración.

## Configuración privada

`dev:infra` crea `infra/.env.local` una sola vez con contraseñas aleatorias independientes para runtime, migraciones y Redis, además de la URL y la clave pública de Auth local. Se conserva al reiniciar y está excluido de Git y del contexto Docker. La clave administrativa local de Supabase se obtiene en memoria mediante `status -o json` únicamente durante el aprovisionamiento, la semilla y la verificación de Storage; no se imprime ni llega al navegador.

El backend lee `infra/.env.local` y después `.env` raíz; las variables del proceso prevalecen. El aprovisionamiento valida host local, puerto, base y roles antes de conectar. El comando está limitado al Supabase local de Pein. No utilizarlo para administrar un entorno remoto. No sustituir URLs locales por credenciales de producción.

## Persistencia y migraciones

- `pein_runtime`: LOGIN, NOINHERIT, sin SUPERUSER, CREATEDB, CREATEROLE, REPLICATION ni BYPASSRLS. Tiene USAGE en `pein`; no puede crear tablas. En `auth` recibe únicamente `USAGE` y lectura de `id`, `user_id` y `not_after` en `auth.sessions`, protegida por una política que exige el sujeto y la sesión actuales.
- `pein_migrator`: rol separado con CREATE en la base local y propietario de `pein` y `pein_meta`. No se utiliza para peticiones de API. Necesita CREATE para establecer los namespaces; no es superusuario.
- Alembic gestiona exclusivamente `pein`; su historial vive en `pein_meta.alembic_version`. Autogenerate excluye los schemas nativos de Supabase, la tabla externa usada solo para la FK a `auth.users` y el propio historial.
- La primera revisión `a4fca9b1eb7d` crea el schema privado y sus privilegios. No introduce entidades de negocio. El downgrade usa RESTRICT para rechazar la eliminación de un schema ocupado.
- La revisión `0567f5deb904` crea identidad, organizaciones, catálogos RBAC y auditoría. Las seis tablas con datos de usuario u organización tienen RLS activada y forzada; sus quince políticas deniegan acceso sin contexto y separan identidad, tenant y soporte explícito.
- Los schemas `pein` y `pein_meta` quedan fuera de la Data API. No hay grants a `anon`, `authenticated` ni `service_role`. Toda API de negocio pasa por FastAPI.

`dev:infra` reaplica `infra/pein-auth-access.sql` de forma idempotente después de iniciar Supabase. El script valida el dueño de `auth.sessions`, concede el acceso mínimo anterior y configura la política de sesión. Cada petición autenticada abre una transacción, establece `app.auth_subject`, `app.session_id` y, cuando procede, `app.organization_id` con alcance local, y los pierde automáticamente al terminar. El rol runtime no puede leer contraseñas, tokens de recuperación ni otros secretos de Auth.

## Identidad, cuentas demo y administrador local

Supabase Auth gestiona registro, confirmación de correo, login y logout. Mailpit recibe los correos del stack local. Pein crea el perfil interno la primera vez que una identidad confirmada llama a la API. La sesión del navegador no se persiste y deja de autorizar tan pronto como Supabase elimina su fila activa de `auth.sessions`.

Con infraestructura y API iniciadas, `npm run seed:local` crea de forma idempotente dos organizaciones y una cuenta por rol para validar permisos. Las contraseñas aleatorias solo se escriben en `.cache/demo-accounts.json`, excluido de Git. Para una cuenta propia, copiar su UUID de perfil desde `/account` y usar `npm run admin:local -- grant-superadmin UUID`; `revoke-superadmin` deshace la concesión. Ambos comandos están fijados al contenedor PostgreSQL local de Pein y rechazan perfiles inexistentes, inactivos o sin correo confirmado.

```powershell
npm run db:migrate
npm run db:check
npm run test:integration
npm run infra:verify
```

`infra:verify` escribe una fila en una tabla técnica con UUID dentro de `pein_meta`, una clave Redis con caducidad y un archivo en un bucket privado con UUID. Detiene y recrea los contenedores conservando volúmenes, comprueba los tres valores, rechaza lectura pública del archivo y ejecuta integración y el round trip del worker. Un bloque de limpieza elimina exclusivamente los recursos de ese UUID, incluso si falla una aserción. Si la infraestructura queda inaccesible y también falla la limpieza, se conserva el error original y se informa del UUID para recuperación; no se borra ningún volumen.

## Salud y worker

`/health` es liveness. `/ready` comprueba aplicación, `SELECT 1` con el rol runtime y `PING` autenticado de Redis. Cada dependencia tiene timeout; un fallo devuelve 503 y un log sin URL ni contraseña. El cierre de la aplicación libera engine y pool Redis. SQLAlchemy usa un pool limitado y crea una sesión independiente por operación.

El worker Linux ejecuta actores con Dramatiq y middleware AsyncIO, con usuario sin privilegios. Su healthcheck envía una tarea y espera confirmación mediante Redis; comprueba consumo real. Namespace `pein:dramatiq`: la cola técnica conserva dos reintentos y respuestas con TTL. La evaluación durable del Checkpoint 12 se detalla al final de este documento. Redis usa AOF con fsync cada segundo; esto no constituye una estrategia de backups de producción.

## Red local

El runner crea la red `pein-local` con `com.docker.network.bridge.host_binding_ipv4=127.0.0.1`, siguiendo la [guía oficial de Supabase](https://supabase.com/docs/guides/local-development). En Docker Desktop 4.90.0 / Engine 29.7.2 de esta máquina, `docker inspect` muestra publicaciones de Supabase en `0.0.0.0` y `::` pese a esa opción. El comportamiento también se reprodujo con un contenedor vacío independiente de Supabase. `dev:infra` y `infra:status` lo detectan y avisan.

Esto significa que no se certifica aislamiento de Supabase frente a la red del host. Utilizar una red de desarrollo de confianza, no exponer estos puertos a Internet y ejecutar `npm run infra:down` al terminar. Redis, FastAPI y Vite se enlazan explícitamente a `127.0.0.1`. No se han cambiado reglas globales de firewall, configuración de Docker ni stacks de otros proyectos. Antes de usar una red compartida no confiable debe resolverse y verificarse el enlace de Docker a localhost.

## Referencias y versiones

La imagen del worker fija por digest Python 3.12 y uv 0.12.11; Redis también se fija por digest. Las imágenes nativas de Supabase las selecciona el CLI fijado. Lockfiles registran SQLAlchemy 2.0.52, psycopg 3.3.5, Alembic 1.19.2, redis-py 7.4.1 y Dramatiq 2.2.1.

Referencias consultadas: [Supabase CLI 2.117.0](https://github.com/supabase/cli/releases/tag/v2.117.0), [configuración local](https://supabase.com/docs/guides/local-development/cli/config), [Data API y schemas](https://supabase.com/docs/guides/api/securing-your-api), [Alembic async](https://alembic.sqlalchemy.org/en/latest/cookbook.html#using-asyncio-with-alembic), [Dramatiq async](https://dramatiq.io/cookbook.html#asyncio-actors) y [atributos de roles PostgreSQL 17](https://www.postgresql.org/docs/17/role-attributes.html).

## Evaluación durable — Checkpoint 12

El worker consume `pein-system` y `pein-evaluations`. `evaluation_jobs` SQL es el registro durable; scanner cada cinco segundos, UUID en Redis, lease de 90 segundos, tres intentos y resultado único. El healthcheck técnico comprueba consumo del broker, no el estado de todas las evaluaciones: consultar POST/GET de evaluación.

`dev:infra` amplía instalaciones previas sin regenerar credenciales existentes: añade `PEIN_WORKER_DATABASE_URL` y `PEIN_LOCAL_WORKER_DB_PASSWORD` si faltan, provisiona `pein_worker` sin privilegios elevados y reconstruye su imagen. Host: `127.0.0.1:15432`; contenedor: `supabase_db_pein-local:5432`. No dar al worker credenciales migrator/runtime ni claves Supabase secretas. Su rol solo lee metadatos de jobs y fuentes del trabajo reservado; actualiza ejecución/resultado sin Auth ni DELETE.

Variables de proveedor del worker: `PEIN_LLM_PROVIDER`, `PEIN_LLM_BASE_URL`, `PEIN_LLM_MODEL` y `PEIN_LLM_API_KEY` proceden del shell o `infra/.env.local` ignorado al recrear el contenedor. El `.env` de la API no se copia automáticamente al worker; configurar ambos expresamente. `localhost` dentro del contenedor designa el worker. Opcionales vacíos se normalizan a ausentes. Fake predeterminado, sin proveedor externo probado en el 12.

Las revisiones `5018aa44f882` y `e43f1fc6dbb6` se aplican incrementalmente; el head de aquella entrega 12 era `e43f1fc6dbb6`, con 27 tablas. El head actual del 25 es `c7e8b4d2a190`, con 34 tablas (31 FORCE RLS y tres catálogos RBAC de lectura). Resultado tipado en JSONB y permisos de columnas: [ADR-007](../docs/decisions/ADR-007-evaluation-rubric-and-durable-jobs.md).
