# Observabilidad de Pein

Fecha: 2026-10-19. Checkpoint 23 cerrado con aprobación de Xavier el 2026-10-20 tras verificación técnica propia del agente. Decisión en [ADR-017](decisions/ADR-017-private-telemetry-and-measured-query-budgets.md); resultados finales en [Checkpoint 23](checkpoints/CHECKPOINT-23.md).

## Qué se registra

JSON estructurado con versión de esquema, correlación y metadatos permitidos. Intentos LLM, STT y TTS: operación, proveedor/modelo, latencia, estado, intento y uso que realmente se haya comunicado. Nombre/versión/hash del prompt de código para LLM; sin prompt en voz. Estado de transporte no equivale a verdad semántica, nota o éxito comercial. No se copia contenido privado del prompt, respuesta, audio o parámetros SQL.

`ai_runs` conserva eventos tenant de intentos reales, incluidos reintentos y cancelaciones. Cada intento tiene UUID propio. Coste/moneda desconocidos son NULL; las agregaciones separan moneda y cuentan muestras con datos conocidos. No se estiman precios ni se convierte moneda. Un fake no se presenta como consumo cero medido.

La cola en memoria es acotada y best-effort; reiniciar abruptamente puede perder eventos pendientes. `ai_dropped`, `error.captured` y estado del buffer permiten detectar fallos. No usar este registro como factura. Los logs siguen emitiéndose aunque SQL no esté disponible. El cierre intenta drenar durante cinco segundos; cada escritura se limita a tres. `PEIN_TELEMETRY_PERSISTENCE_ENABLED=false` conserva logs/medidas y desactiva sólo la persistencia. `PEIN_TELEMETRY_BUFFER_CAPACITY` admite 16-4096, por defecto 256.

## Consulta autorizada

Aplicar migraciones con `npm run db:migrate`, actualizar el worker con el procedimiento de infra y arrancar `npm run dev`. Las lecturas usan el mismo bearer en header que el resto de la API; nunca enviarlo por URL ni pegarlo en capturas/logs.

- `GET /v1/organizations/{organization_id}/observability/ai-runs`: `audit.read` actual (OrganizationAdmin), rango `start`/`end` con zona horaria, máximo 31 días, últimos siete por defecto. `limit` 1-100 y `offset` 0-10000. Orden temporal/UUID estable.
- `GET /v1/organizations/{organization_id}/observability/ai-usage`: mismo permiso/rango; hasta 200 grupos por operación/proveedor/modelo/estado/moneda y bandera `truncated`. Sumas conocidas con recuento de cobertura, sin un total que mezcle monedas o rellene NULL con cero.
- `GET /v1/platform/observability`: exige `platform.support` comprobado en SQL. Sólo métricas del proceso API actual desde su arranque, fingerprints de consulta y buffer; no estadísticas globales de flota ni detalle de tenants.

SalesManager, Coach, SDR y Candidate no reciben acceso a esta telemetría por su rol. Revocar membresía/permiso surte efecto en la siguiente operación. RLS forzada, sin Data API pública y sin permisos de lectura al worker. El catálogo actual incorpora 34 tablas: 31 con RLS forzada y tres catálogos RBAC estáticos de sólo lectura; las cifras del 22 describen el esquema anterior.

## SQL, WebSockets y jobs

HTTP registra duración, código, ruta parametrizada y número/tiempo de consultas. Cada consulta actualiza contadores y duración; consultas de al menos 250 ms emiten fingerprint, sin SQL/valores. Hay hasta 64 fingerprints más un bucket `other`. Son tiempos de cursor, no todo el coste de hidratación o transacción.

WS registra apertura/cierre, actividad, código, frames y bytes, duración y coste SQL. No inspecciona texto o audio para medir. Jobs registran dispatcher, trabajos publicados, estado/intentos de evaluación, espera desde disponibilidad, duración y consultas; los logs del worker son independientes del snapshot de proceso API. El resultado durable y leases siguen perteneciendo a `evaluation_jobs`.

El tracker de errores acepta sólo origen, código seguro e ID. El adaptador actual escribe JSON local; exportadores remotos pueden implementar el contrato sin recibir excepciones o contenido privado. No se configura Sentry/OTel ni se envían datos a terceros automáticamente.

## Medición local

PostgreSQL/Auth/Redis reales en Docker Desktop, proveedores fake y cinco muestras de perfil por pasada. Antes: 16 consultas por perfil; después: seis (62,5 % menos). Un lote de 12 valores de contexto pasa de 12 consultas a una, conservando aislamiento LOCAL. Mediana observada del perfil: 79,17 a 63,90 ms; muestra pequeña con ruido de máquina/red, sin inferencia de SLA ni promesa productiva. La duración de un único lote incluye adquirir conexión y no se presenta como benchmark general.

```powershell
npm run check
npm run test:integration
npm run security:scan
```

Tests dedicados: `backend/tests/test_observability.py` y `backend/tests/test_observability_integration.py`. Los artefactos de medición opcionales quedan en `.cache`, sin usuarios, SQL o credenciales. Antes de optimizar otra consulta, medir con datos/rol reales y revisar su plan; no forzar índices ni desactivar RLS para conseguir un resultado favorable. [Supabase](https://supabase.com/docs/guides/observability/inspect) distingue estadísticas acumuladas y snapshots; [PostgreSQL](https://www.postgresql.org/docs/17/using-explain.html) documenta que EXPLAIN ANALYZE ejecuta la consulta. No se resetean estadísticas ni se cancela trabajo ajeno.

## Advisors locales y trabajo pendiente

Actualización del 25 (2026-10-31): `c7e8b4d2a190` elimina los cinco avisos de search_path; resultado actual **0 ERROR / 166 WARN** (134 initplans y 32 políticas permisivas). El bloque siguiente conserva la medición original del 23. La [revisión final](PRODUCTION_READINESS.md) y la [guía operativa](INSTALLATION_AND_USER_GUIDE.md) recogen configuración, límites de escala y pendientes de lanzamiento.

`supabase db advisors --local --workdir infra --type all --fail-on error --output json` (CLI fijado 2.117.0) termina con código 0, con **0 ERROR y 171 WARN**, no con una auditoría sin avisos. Son 134 recomendaciones `auth_rls_initplan`, 32 `multiple_permissive_policies` y cinco `function_search_path_mutable`. Cinco recomendaciones de initplan corresponden a las políticas nuevas de `ai_runs`; las restantes ya afectan a tablas/funciones anteriores. No son resultados de pruebas de carga.

Las políticas permisivas existentes combinan accesos legítimos por propietario, equipo o candidato; fusionarlas exige preservar esa lógica OR. Las cinco funciones señaladas pertenecen a evaluaciones/selección anteriores, son SECURITY INVOKER y sus referencias de negocio están calificadas con `pein`. El catálogo confirma que runtime, worker, anon y authenticated no tienen CREATE en `pein`/`public` ni BYPASSRLS. Eso acota la exposición actual, pero no elimina la recomendación de fijar search_path.

Antes de producción se debe fijar search_path en esas funciones con una migración revisada y medir planes/carga representativa para decidir dónde convertir `current_setting` a initplans o consolidar políticas. Se conserva este inventario como pendiente explícito de preparación productiva del 25; no se reescriben masivamente políticas ni se atribuye una mejora sin medir. Las pruebas de permisos, revocación, FK tenant y FORCE RLS verifican la autorización actual, no el rendimiento a gran escala.

## Retención y operación

Política de metadatos: mantenimiento acotado por organización, mínimo 30 días antes de ser elegible para poda. Usa la conexión separada `PEIN_MIGRATION_DATABASE_URL`, nunca credenciales migrator en API/worker. La revisión `978759c72e9a` permite al propietario/migrator, sujeto a FORCE RLS, leer y eliminar sólo metadatos antiguos de la organización indicada; no añade UPDATE ni derechos de mantenimiento a runtime/worker.

```powershell
# Sustituir por el UUID de la organización administrada; por defecto sólo cuenta.
npm run telemetry:prune -- --organization-id UUID --before 2026-09-01T00:00:00+00:00
# Aplicar explícitamente un lote de hasta 1000 filas antiguas de esa organización.
npm run telemetry:prune -- --organization-id UUID --before 2026-09-01T00:00:00+00:00 --apply
```

`--before` admite sólo fechas con zona horaria de hace al menos 30 días; puede omitirse para usar ese mínimo. Cada ejecución limita la eliminación a 1000 filas y devuelve elegibles/eliminadas. Repetir intencionadamente si queda otro lote. DELETE toma sus bloqueos sin requerir una política UPDATE para un SELECT FOR UPDATE; RLS limita además la edad/organización. La prueba real confirma dry-run sin cambios, exclusión de otra organización y conservación de eventos recientes. No se instala una tarea programada ni se elimina historial ajeno durante el desarrollo.

Producción debe configurar agregación de logs, alertas de pérdida/error/latencia, retención y ejecución periódica del mantenimiento; también capacidad y concurrencia según carga real. Elevar capacidad del buffer no resuelve una DB caída. Los límites de hosting/red/voz y las pruebas físicas pendientes del 21-22 continúan vigentes. CI/CD permanece en 24; puesta en producción y guía completa en 25.
