# ADR-017 — Telemetría privada y consultas medidas

Fecha: 2026-10-19. Checkpoint 23 cerrado con aprobación de Xavier el 2026-10-20 tras verificación técnica propia del agente; autorizado tras cerrar el 22 en `7261a54`.

## Decisión

Los observadores reciben sólo metadatos tipados de cada intento. El transporte conserva sus logs JSON y añade un observador sustituible; los decoradores STT/TTS conservan los ports de voz. No cambia el modelo, prompt, motor, puntuación ni calidad de voz. Un fallo del exportador no cambia una respuesta válida del proveedor.

`ai_runs` pertenece a observabilidad: organización obligatoria, referencias compuestas a llamada/rama/job, prompt de código mediante nombre/versión/hash y valores desconocidos nulos. `command_id` es correlación, sin FK: un intento rechazado/cancelado puede no llegar a confirmar el comando de negocio. Los probes se atribuyen a la organización que desencadena el probe; las ejecuciones sin organización sólo aparecen en logs/contadores, sin filas globales mezcladas.

El productor no espera a SQL. Una cola de 256 eventos por defecto, configurable y acotada, escribe fuera de la transacción de negocio, con plazo por escritura y cierre limitado. Saturación/indisponibilidad provocan pérdidas contabilizadas y códigos seguros de error. No es un ledger de facturación ni garantiza conservación ante muerte abrupta del proceso. Un UUID de evento evita duplicados; `ON CONFLICT DO NOTHING` sin target evita exigir SELECT implícito a un escritor que sólo tiene INSERT. La primera integración detectó ese requisito al especificar el target; se corrige la sentencia, sin ampliar lectura al worker.

RLS forzada y ningún acceso de roles de navegador. Runtime añade metadatos con contexto backend de organización y sólo consulta con `audit.read` y membresía activa; la API revalida ese permiso en cada lectura. Worker sólo inserta ejecuciones de evaluación/probe vinculadas a sus metadatos de job, sin SELECT/UPDATE/DELETE de `ai_runs`. La lectura de métricas generales de proceso exige `platform.support` actual. No se usa SECURITY DEFINER ni bypass de RLS.

Correlación mediante ContextVar con restauración al salir: ID de petición/conexión/job, sin JWT. SQLAlchemy mide ejecuciones de cursor y hashes acotados de sentencias; nunca se retienen SQL, parámetros, cabeceras o cuerpos. HTTP usa la plantilla de ruta; WS cuenta frames/bytes y cierre sin leer su contenido. El tracker sustituible sólo acepta origen/código/ID, sin objetos de excepción o trazas.

## Medición antes de optimizar

La instrumentación midió 16 consultas por `/v1/me` y 12 para un lote de 12 valores de contexto. Se agrupan exclusivamente los `set_config` independientes en una sentencia parametrizada, manteniendo `true` (LOCAL). Después: seis consultas por perfil y una por lote; una prueba real verifica que los valores desaparecen al terminar la transacción. No se añaden índices o cachés especulativas a las consultas de negocio. Los índices nuevos de telemetría soportan sus filtros, FK y retención.

Resultados definitivos, mantenimiento y límites en [Observabilidad](../OBSERVABILITY.md) y [Checkpoint 23](../checkpoints/CHECKPOINT-23.md). Fuentes: [eventos SQLAlchemy](https://docs.sqlalchemy.org/en/20/core/events.html), [EXPLAIN PostgreSQL 17](https://www.postgresql.org/docs/17/using-explain.html), [estadísticas Supabase](https://supabase.com/docs/guides/observability/inspect).
