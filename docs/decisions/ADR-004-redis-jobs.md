# ADR-004 — Dramatiq y Redis con registro durable de trabajos

Fecha: 2026-09-09. Estado: aceptado al validar el Checkpoint 0 e iniciar el Checkpoint 1 el 2026-09-09.

## Contexto

Evaluaciones completas, generación de escenarios y procesamiento de audio pueden durar más que una petición y requieren recuperación. `FastAPI BackgroundTasks` no cubre el ciclo de trabajo durable solicitado. El entorno de Xavier es Windows; el worker se ejecutará en Linux dentro de Docker.

## Decisión

`JobQueuePort` en aplicación y adaptador Dramatiq con broker Redis. Se elige por un modelo de actores acotado al trabajo requerido. Actores async usarán middleware AsyncIO, con un loop por proceso worker y una sesión SQL por tarea. Esa capacidad y sus límites de concurrencia están documentados en el [cookbook de Dramatiq](https://dramatiq.io/cookbook.html#asyncio-actors).

La cola transporta IDs, tipo/version y organización; no prompts completos, transcripciones ni credenciales. PostgreSQL conserva estado y resultados; Redis no es la fuente única de existencia de un trabajo.

El dispatcher tendrá un rol técnico con permiso explícito solo sobre columnas de despacho y referencias de jobs de todas las organizaciones; no sobre transcript, escenarios o informes. RLS/políticas y privilegios de columnas acotan esa excepción operativa, sin conceder `BYPASSRLS`. El worker reconstruye el contexto del tenant de cada trabajo antes de acceder a datos de negocio. Las operaciones síncronas del broker quedan fuera del loop de la API.

## Entrega y recuperación

1. El caso de uso escribe el cambio de negocio y `job_runs` pendiente en la misma transacción. La fila funciona como outbox del trabajo.
2. Un dispatcher consulta filas pendientes y publica en Redis fuera de esa transacción. Una caída entre publicación y marcado puede duplicar entrega; el worker debe soportarlo.
3. El worker reclama el trabajo con lease, verifica estado/contexto y ejecuta el caso de uso. Resultado y estado completado se confirman juntos. Si ya terminó, una entrega duplicada no repite los efectos de negocio.
4. Un reconciliador vuelve a despachar trabajos pendientes o con lease caducado, con backoff y máximo de intentos. Los fallos permanentes quedan visibles y pueden reintentarse de forma autorizada.
5. El cierre de una simulación y la solicitud de evaluación comparten commit. La API devuelve un ID consultable y el frontend sigue el estado.

Se asume entrega al menos una vez; no se promete exactly-once. Dramatiq puede volver a entregar mensajes tras caídas del worker, lo que refuerza la necesidad de idempotencia: [persistencia de mensajes](https://dramatiq.io/advanced.html#message-persistence). Redis tendrá persistencia y recuperación verificadas, pero un resultado no dependerá de una clave de caché.

## Alternativas y consecuencias

Celery aporta un ecosistema amplio y opciones de workflows/scheduling, pero no se necesita esa amplitud inicialmente. Una cola propia basada solo en listas Redis exigiría mantener reintentos, acknowledgements y supervisión. Dramatiq más outbox añade estado y reconciliación, a cambio de no perder el trabajo si el broker está temporalmente caído.

No ejecutar CPU intensiva en el loop async de la API. Separar colas pesadas e interactivas si las medidas lo requieren. Análisis/respuesta en vivo tiene su propio protocolo de comandos; no espera detrás de importaciones en esta cola.

## Fases

Checkpoint 2 configura broker, worker y healthchecks. La tabla durable tenant y el dispatcher de negocio se incorporan al primer trabajo pesado, en el Checkpoint 12; no se crean organizaciones anticipadamente para satisfacer una FK. Generación en 17 y audio en 18 reutilizan el contrato.

Pruebas: worker muerto durante ejecución, doble entrega, Redis caído entre commit y dispatch, timeout, lease expirado, intento máximo y tenant revocado. No están implementadas en este checkpoint.

## Implementación del Checkpoint 12

El primer caso pesado utiliza `evaluation_jobs` como solicitud/resultado en lugar de una tabla genérica `job_runs`. El POST posterior al cierre confirma SQL sin depender de Redis. La UI del 13 podrá solicitarlo al abrir el informe. La solicitud no se crea automáticamente al cerrar una llamada con rewind pendiente: adaptación acotada del punto 5 documentada en [ADR-007](ADR-007-evaluation-rubric-and-durable-jobs.md).

Se mantienen Dramatiq, scanner, lease, tres intentos, backoff y resultados idempotentes. Dispatcher/ejecutor comparten rol técnico limitado; acceso a fuentes requiere token de reserva viva. Mensajes solo UUID. Integración verifica entrega duplicada, reserva vencida, propietario tardío, agotamiento, RLS y entrega real Redis/worker. La caída física de Redis durante evaluación no se atribuye a esas pruebas. FAILED se conserva; reproceso administrativo explícito todavía no implementado.
