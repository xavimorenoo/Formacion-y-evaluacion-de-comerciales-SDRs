# Modelo de datos inicial

Fecha: 2026-11-01. Estado: Checkpoints 0-20 validados manualmente; 21 cerrado en `febfc0b` tras verificación técnica y aprobación de Xavier. Checkpoint 22 cerrado en `7261a54` con aprobación de Xavier tras verificación técnica. Checkpoint 23 cerrado en `00ad1c3` con aprobación de Xavier tras verificación técnica propia del agente. Checkpoint 24 cerrado en 474acc4 con CI aprobada y validación técnica delegada por Xavier el 2026-10-31. Checkpoint 25 cerrado técnicamente el 2026-11-01 tras la validación manual delegada solicitada por Xavier. Desarrollo del roadmap 0–25 completado en su alcance; entrega 25 autorizada por Xavier el 2026-11-01 para commit/push a origin/main. CI de la entrega y preparación del lanzamiento son condiciones de publicación del servicio.


## Proyección de benchmarks — Checkpoint 20

No cambia el esquema: head `975d1408d700`, 33 tablas: 30 con RLS forzada y tres catálogos RBAC estáticos de sólo lectura para runtime. `BenchmarkScenario` se calcula desde simulaciones, versiones, evaluaciones y metadatos existentes. No duplica puntuaciones ni añade una historia de migración. Consultas propias con índices existentes; catálogo de cien versiones, muestra reciente de cien intentos y paginación de veinte.

CTE recursiva de ramas con límites de turnos/eventos para conservar prefijos heredados y excluir descartados. Agrega cobertura/perfiles de audio y observa perfiles de análisis sin modificar ni conservar copias de transcript/audio. No se amplían permisos. Validación de drift y planes/volúmenes se mantienen; revisión dedicada de performance en el 23. [ADR-014](decisions/ADR-014-version-specific-benchmark-progression.md).

## Replays y momentos — Checkpoint 19

`learning_replays` guarda publicación, participante, rama/revisión finales, contexto sellado, payload tipado del informe y fecha opcional de retirada. FK compuestas unen organización/simulación/rama y membresía. Un índice único parcial permite una sola publicación activa por llamada. UPDATE runtime sólo sobre `revoked_at`; el payload no se modifica y la retirada no puede revertirse. Publicar de nuevo exige otro ID. Los listados leen columnas de resumen, sin cargar cada transcript.

`learning_moments` guarda cita exacta y FK al turno/rama originales, replay, título, explicación, SPIN, objeción, contexto, autor, estado, revisión y confirmación. FK compuestas cierran el tenant y la simulación; índices por estado/fecha, replay y turno. Trigger comprueba cita SDR y pertenencia a la ruta efectiva de la copia, contexto y objeción activada. UPDATE runtime sólo permite campos de moderación; exige incrementar revisión y no permite reactivar un momento retirado. Sin DELETE runtime.

La migración Alembic `975d1408d700_add_internal_replays_and_curated_moments.py` crea ambas tablas con RLS ENABLE/FORCE, políticas de lectura/curación y tres capacidades RBAC con nueve vínculos a roles. Sin grants de anon, authenticated, service_role o worker. No cambia las políticas de las tablas originales. La copia conserva contenido del transcript/evaluación: cualquier política futura de borrado o retención deberá incluir replays y momentos conjuntamente. Retirar oculta, no borra físicamente. [ADR-013](decisions/ADR-013-internal-replays-and-editorial-moments.md).

## Metadatos de voz — Checkpoint 18

La migración `374546a75919_add_private_voice_segment_metadata.py`, generada con Alembic y revisada explícitamente, crea `pein.simulation_voice_segments`. Guarda IDs de organización/simulación/rama, speaker, texto, proveedor/modelo, MIME, bytes contados, duración de captura, duración opcional del proveedor, confianza opcional, latencia, fecha y revisión. SDR puede vincularse a `command_id`; PROSPECT debe apuntar a `turn_id`. No contiene audio, rutas ni claves de objetos.

FK compuestas cierran organización/simulación/rama/turno/comando. CHECK valida forma, límites y speaker; índices de llamada, primer audio PROSPECT por turno y captura SDR vinculada por comando. Trigger impide reasignar un vínculo y exige comando de la misma revisión/rama; salida PROSPECT debe coincidir con el turno confirmado. Runtime tiene SELECT/INSERT y UPDATE sólo de `command_id`, sin DELETE. RLS ENABLE/FORCE reutiliza el acceso a la simulación y exige membresía del participante. No se amplían grants públicos ni de worker.

La consulta de duraciones enlaza metadatos y turnos efectivos autorizados. Sólo incluye capturas vinculadas a un comando confirmado y síntesis de turnos vigentes; no cambia la evaluación sellada. Los metadatos de la primera síntesis se conservan aunque se reproduzca/regenere después. La retención conjunta del transcript incluye este texto duplicado; no basta eliminar un turno aisladamente. [ADR-012](decisions/ADR-012-provider-agnostic-voice.md).

## 1. Convenciones y fronteras

- PostgreSQL de Supabase es la única base de negocio. Esquema privado propuesto: `pein`, fuera de los esquemas expuestos a Data API. `auth` y `storage` son responsabilidad de Supabase.
- UUID para identidades. Tiempos `timestamptz` en UTC; duración en milisegundos enteros. `created_at` en todos los registros; `updated_at` solo en registros mutables. Eventos/versiones tienen fechas de ocurrencia/publicación, no un `updated_at` ficticio.
- Toda tabla empresarial lleva `organization_id NOT NULL`. Excepciones globales explícitas: usuarios, catálogos de roles/permisos y concesiones de rol de plataforma. Organization es la raíz. Prompts de plataforma se versionan como recursos del código; los registros tenant de ejecución siempre tienen organización.
- Además de PK, cada raíz tenant tiene `UNIQUE (organization_id, id)`. Las relaciones empresariales usan FK compuestas con organización. Cuando hace falta, incluyen también escenario, versión, simulación o rama para garantizar el ámbito más estrecho.
- Columnas y relaciones consultables se normalizan. JSONB se reserva para snapshots sellados, borradores, condiciones tipadas, configuración de dificultad, payloads de eventos y metadatos heterogéneos con `schema_version`. No se usa como sustituto de todas las FK.
- Enums tipados en dominio; en PostgreSQL, códigos con `CHECK` para conjuntos cerrados o FK a catálogo para RBAC. Nada de cadenas arbitrarias para estados.
- No hay soft delete global. Catálogos pueden archivarse; actividad y versiones tienen retención y borrado controlado. Borrar una organización no ejecuta un `CASCADE` indiscriminado sobre toda la plataforma.
- RLS con rol runtime sin `BYPASSRLS`, filtros de aplicación y FK compuestas se complementan. [SECURITY](SECURITY.md) define el contexto de conexión y sus excepciones.

## 2. Diagrama de pertenencia y versiones

Diagramas simplificados: las relaciones dibujadas representan las FK compuestas descritas después; no omiten la organización en la implementación futura.

```mermaid
erDiagram
    USERS ||--o{ ORGANIZATION_MEMBERSHIPS : pertenece
    ORGANIZATIONS ||--o{ ORGANIZATION_MEMBERSHIPS : incluye
    ORGANIZATION_MEMBERSHIPS ||--o{ MEMBERSHIP_ROLES : recibe
    ROLES ||--o{ MEMBERSHIP_ROLES : concede
    ROLES ||--o{ ROLE_PERMISSIONS : contiene
    PERMISSIONS ||--o{ ROLE_PERMISSIONS : define
    ORGANIZATIONS ||--o{ SCENARIOS : posee
    SCENARIOS ||--o{ SCENARIO_VERSIONS : publica
    SCENARIO_VERSIONS ||--o{ SCENARIO_FACTS : sella
    SCENARIO_FACTS ||--o{ SCENARIO_FACT_DEPENDENCIES : requiere
    SCENARIO_VERSIONS ||--o{ SCENARIO_OBJECTIONS : configura
    SCENARIO_VERSIONS ||--o{ SCENARIO_RULES : aplica
    SCENARIO_VERSIONS ||--o{ ASSIGNMENTS : fija
    ORGANIZATION_MEMBERSHIPS ||--o{ ASSIGNMENTS : recibe
    SCENARIO_VERSIONS ||--o{ SIMULATIONS : ejecuta
    ASSIGNMENTS o|--o{ SIMULATIONS : origina
```

## 3. Identidad y organización — Checkpoint 3

| Tabla / dueño | Campos principales | Claves y restricciones |
| --- | --- | --- |
| `users` / identity | `id`, `auth_subject`, `display_name`, `status` | PK `id`; `UNIQUE(auth_subject)`; vínculo único al UUID de `auth.users.id` mediante FK del adaptador, con borrado controlado |
| `organizations` / organizations | `id`, `name`, `slug`, `status`, `retention_policy` | PK; slug único; política con esquema validado |
| `organization_memberships` / organizations | `id`, `organization_id`, `user_id`, `status`, fechas | FK a organización y usuario; `UNIQUE(organization_id, user_id)` y `(organization_id, id)` |
| `roles` / organizations | `id`, `code`, `scope` | Código único; scope `ORGANIZATION` o `PLATFORM` |
| `permissions` / organizations | `id`, `code` | Código único y semántico: por ejemplo `scenario.publish`, `simulation.read_own` |
| `role_permissions` / organizations | `role_id`, `permission_id`, fecha | PK compuesta; FK a ambos catálogos |
| `membership_roles` / organizations | `organization_id`, `membership_id`, `role_id`, `scope`, fecha | PK organización/membresía/rol; FK tenant de membresía; `scope=ORGANIZATION` y FK `(role_id, scope)` a rol |
| `platform_user_roles` / organizations | `user_id`, `role_id`, `scope`, fecha | PK usuario/rol; `scope=PLATFORM` y FK `(role_id, scope)` a rol |

`roles` expone también `UNIQUE(id, scope)` para esas FK. SuperAdmin nunca se concede como rol de una membresía. Candidate no se combina con roles de personal dentro de la misma organización; el caso de uso de concesión aplica esa invariante en una transacción con bloqueo de la membresía.

No duplicar contraseñas ni refresh tokens en `users`. El vínculo externo queda en infraestructura; la entidad de dominio usa su ID interno. Los datos de perfil global se consultan solo por el propio usuario o mediante proyección autorizada de una membresía compartida, no mediante listados globales de usuarios.

Implementación del Checkpoint 3: `users` usa `active` en lugar de un estado textual; `organizations` y `organization_memberships` también usan activación booleana, suficiente para las transiciones existentes. `organizations` todavía no incorpora política de retención porque ningún dato sujeto a retención existe. `audit_events` registra actor, organización, acción, ID objetivo y fecha sin secretos. Los catálogos incluyen `OrganizationAdmin`, `SalesManager`, `Coach`, `SDR`, `Candidate` y `SuperAdmin`, con permisos mínimos de organización, miembros, auditoría y soporte.

Las tablas `users`, `organizations`, `organization_memberships`, `membership_roles`, `platform_user_roles` y `audit_events` tienen RLS activada y forzada. El contexto SQL usa `app.auth_subject`, `app.session_id` y `app.organization_id` con `SET LOCAL`; sin contexto válido no hay acceso. La API vuelve a comprobar membresía, permisos y reglas de dominio en cada transacción. Las pruebas reales cubren aislamiento entre dos organizaciones, reutilización del pool sin contexto heredado, revocación, último administrador y dos desactivaciones concurrentes.

## 4. Catálogos y escenarios — Checkpoints 5 y 6

| Tabla / dueño | Campos principales | Claves y restricciones |
| --- | --- | --- |
| `prospect_personas` / prospects | `id`, org, nombre, personalidad, estilo y ocho parámetros, autor, fechas | Valores 0-100, estilo enumerado, `UNIQUE(org, id)` y archivo lógico |
| `scenarios` / scenarios | `id`, org, título, descripción, archivo, autor y fechas | Identidad estable del escenario; `UNIQUE(org, id)`; el estado visible se deriva de archivo y versiones |
| `scenario_drafts` / scenarios | org, `scenario_id`, brief público, snapshot y origen de persona, dificultad, facts, dependencias, objeciones, revisión, autor de cambio y fecha | PK `(org, scenario_id)`; FK tenant a escenario; JSONB con tipo comprobado; revisión positiva para concurrencia optimista |
| `scenario_versions` / scenarios | `id`, org, `scenario_id`, `version_number`, `public_brief`, snapshot de persona, dificultad efectiva, versión de esquema, `content_hash`, `sealed`, autor/fecha | `UNIQUE(org, scenario_id, version_number)`; FK tenant a escenario/persona; SHA-256; cierre diferido obligatorio |
| `scenario_facts` / scenarios | `id`, org, versión, clave, nombre, descripción, capa SPIN, peso, categoría, flags, condición de desbloqueo, divulgación y contradicción | `UNIQUE(org, version, key)`; peso 0-100; FK de contradicción dentro de la versión; ruido con peso cero |
| `scenario_fact_dependencies` / scenarios | org, versión, `fact_id`, `prerequisite_fact_id`, `required_provenance` | PK org/versión/fact/prerrequisito; dos FK `(org, version, fact_id)`; `CHECK(fact_id <> prerequisite_fact_id)` |
| `scenario_objections` / scenarios | `id`, org, versión, código, trigger, respuestas permitidas, condición de resolución, prioridad | Único código por versión; FK tenant/versión; condición tipada |

`org` y `version` en las tablas son abreviaturas documentales de `organization_id` y `scenario_version_id`. Afirmaciones públicas contradictorias se modelan como facts públicos atribuidos a su fuente y se proyectan al brief. La validación de publicación exige que la referencia de contradicción sea pública; una FK sola no comprueba ese predicado.

El builder guarda un snapshot mutable en `scenario_drafts`. Cada actualización compara la revisión esperada y la incrementa; si otro editor guardó antes, la operación falla con conflicto en vez de sobrescribir. La fila conserva valores tipados serializados, pero la publicación vuelve a construir y validar el agregado completo en dominio.

El adaptador materializa una versión validada en tablas normalizadas y snapshots JSONB dentro de una única transacción. Bloquea el escenario, asigna el siguiente número, inserta `sealed = false`, añade facts, dependencias y objeciones y sella al final. Un constraint trigger diferido impide confirmar una versión abierta o sin fact privado puntuable. Otros triggers bloquean añadir, actualizar o borrar hijos y modificar o borrar la cabecera después del sellado. Publicar no borra el borrador y una edición posterior puede producir otra versión sin cambiar las anteriores.

El runtime no puede desellar ni borrar versiones. Triggers y permisos complementan la invariancia de dominio; la única excepción técnica actual es una variable reservada a un rol privilegiado para limpiar datos efímeros de pruebas. La futura eliminación por retención será una operación privilegiada y auditada. El hash se recalcula al hidratar y detecta cambios accidentales, pero no sustituye permisos. Las referencias futuras de intentos y asignaciones usarán `RESTRICT`.

## 5. Simulaciones, ramas y coach — Checkpoints 7-11

```mermaid
erDiagram
    SIMULATIONS ||--|{ SIMULATION_BRANCHES : conserva
    SIMULATIONS ||--o| SIMULATION_TURN_LEASES : reserva
    SIMULATION_BRANCHES o|--o{ SIMULATION_BRANCHES : bifurca
    SIMULATION_BRANCHES ||--o{ SIMULATION_COMMANDS : procesa
    SIMULATION_BRANCHES ||--o{ SIMULATION_TURNS : registra
    SIMULATION_BRANCHES ||--o{ SIMULATION_EVENTS : explica
    SIMULATION_BRANCHES ||--o{ SIMULATION_STATE_SNAPSHOTS : restaura
    SIMULATION_TURNS ||--o{ DISCOVERED_FACTS : evidencia
    SCENARIO_FACTS ||--o{ DISCOVERED_FACTS : revela
    SIMULATION_BRANCHES ||--o{ COACH_INTERVENTIONS : recibe
    SIMULATION_BRANCHES ||--o{ COACHING_COMMANDS : confirma
    SIMULATION_BRANCHES ||--o{ EVALUATIONS : evalua
    EVALUATIONS ||--o{ EVALUATION_METRICS : mide
    EVALUATIONS ||--o{ EVALUATION_EVIDENCE : fundamenta
```

| Tabla / dueño | Campos principales | Claves y restricciones |
| --- | --- | --- |
| `assignments` / simulations | `id`, org, `scenario_version_id`, `participant_membership_id`, `assigned_by`, fechas, máximo de intentos, modo/política, `benchmark_key` opcional | FK tenant a participante, asignador y versión; intentos positivos; fechas coherentes; primera implementación en 14-15 |
| `simulations` / simulations | `id`, org, versión, participante, hipótesis, semilla, versión de motor, status, estado JSONB, rama activa, revisión, secuencias, resultado, pérdida, point of no return, inicio/fin y `excluded_seconds` | FK tenant a versión y participante; checks de forma terminal/resultado; CAS por revisión; rama coherente al commit; exclusión no negativa |
| `simulation_turn_leases` / simulations | org, simulación, UUID de reserva, comando/hash/revisión esperada, inicio y caducidad | PK simulación; UUID único; FK tenant a simulación; caducidad posterior al inicio; RLS forzada; sin transcript |
| `simulation_branches` / simulations | `id`, org, simulación, status, fecha, padre, snapshot de bifurcación y posiciones heredadas | FK con org/simulación; como máximo una rama activa; padre descartado y snapshot propio con posiciones exactas |
| `simulation_commands` / simulations | ID de comando, org, simulación, rama, hash, revisión esperada, texto SDR, recibo JSONB y fechas | PK idempotente; FK a rama; solo comandos completados en esta fase |
| `simulation_turns` / simulations | `id`, org, simulación, rama, comando, índice, speaker, texto, tiempo activo y fecha | `UNIQUE(org, simulation, branch, turn_index)`; FK diferida al comando; speaker tipado |
| `simulation_events` / simulations | `id`, org, simulación, rama, secuencia, tipo, versión, detalles JSONB, turno causal, tiempo activo/UTC | `UNIQUE(org, simulation, sequence)`; append-only y causalidad tenant/rama |
| `simulation_state_snapshots` / simulations | `id`, org, simulación, rama, comando, revisión, posiciones, estado/resultados, point of no return, versión y hash | Snapshot inicial y previo a cada comando; FK org/simulación/rama; inmutable |
| `discovered_facts` / simulations | `id`, org, simulación, rama, versión/fact, clave, turnos prospecto/pregunta, procedencia, pain speaker y fecha | FK fact con org/versión y simulación con esa versión; procedencia descubierta exige pregunta |
| `coach_interventions` / coaching | `id`, org, simulación, rama, turno causal, trigger/version, snapshot objetivo, explicación, recomendación, cita y resolución | FK compuestas de turno/snapshot; índice único de intervención pendiente; resolución y fecha emparejadas |
| `coaching_commands` / coaching | UUID, org/simulación/rama, hash de entrada, acción, revisión confirmada y fecha | Recibo de idempotencia, hash SHA-256, acción tipada y revisión positiva; inserción sin actualización ni borrado runtime |

La revisión `d7e6f8a3c412` expone las claves `UNIQUE` compuestas de simulación, rama y turno necesarias para todas las FK. `simulations` incluye además la versión para que `discovered_facts` no pueda apuntar a otro mundo sellado. Las asignaciones y su FK opcional se incorporan en los Checkpoints 14-15; los primeros intentos son práctica libre autorizada.

`active_branch_id` referencia una rama de la misma simulación mediante FK diferida. Un constraint trigger comprueba el estado final de la fila: una simulación activa exige rama `ACTIVE` y una terminada conserva el puntero a su rama `CLOSED`. El índice parcial impide dos ramas activas. El trigger se ejecuta con los permisos y RLS del invocador.

La revisión `f6067cee7586` añade reserva de turno y acumulación del reloj excluido. El runtime recibe únicamente `SELECT`, `INSERT` y `DELETE` sobre reservas, y permiso de actualización del nuevo campo del intento; no se conceden privilegios a los roles de Data API. El trigger diferido de rama vuelve a leer la fila actual al commit para comprobar el estado final cuando varias actualizaciones ocurren en la misma transacción. La integración cubre la acumulación de exclusión y el cierre sin debilitar la invariante.

El Checkpoint 10 no añade migración. `simulation_events.type` ya es texto y `details` un objeto JSONB versionado, por lo que admite `TurnAnalyzed` y `AnalysisEvidence` con las mismas FK causales, RLS e inmutabilidad. El primero contiene clasificación, palabras, monólogo, flags de prematuridad y metadatos de reglas/proveedor/prompt. El segundo guarda clase, cita, offsets Unicode `[start,end)`, fuente, confianza, valor opcional y `accepted`. La aplicación comprueba cada cita contra su turno antes de confirmar; la integración lo verifica también con `substring` PostgreSQL. El comando, ambos turnos, evidencia y snapshot se confirman juntos. No hay plan LLM original ni tabla nueva de puntuación; `ai_runs` sigue previsto para el 23.

Las evidencias son datos privados derivados del transcript, incluidos hallazgos rechazados. No forman parte de las respuestas públicas de práctica. La retención y eliminación futuras deben incluir estas filas junto al historial del intento.

El 11 aplica `fb24424bd0a2` y `bf23dbbd27af`. Añade modo ON/OFF, puntero/instante de pausa, tiempo acumulado y contador de rewind a `simulations`, además del linaje y las dos tablas de coach. Una pausa abierta usa `PAUSED_COACH`; una pérdida conserva `ENDED` con intervención pendiente. Checks emparejan el puntero con su fecha y modo ON. La FK diferida exige intervención de la rama activa.

`validate_coaching_lineage` exige padre existente descartado, misma organización/simulación, snapshot `RUNNING` del padre y posiciones heredadas exactas. El runtime no puede editar los metadatos de linaje. Estos controles evitan construir ciclos por las operaciones concedidas; el lector también rechaza ancestría ausente/cíclica. La secuencia de eventos es global y creciente; el orden de conversación se reconstruye por linaje, sin concatenar todos los sufijos.

Ambas tablas tienen RLS activada y forzada, sin concesiones a Data API. El runtime puede insertar y leer solo su propia llamada autorizada; en una intervención pendiente solo puede actualizar resolución/fecha. Las referencias de padre y snapshot usan `NO ACTION DEFERRABLE INITIALLY DEFERRED`: al confirmar deben seguir siendo válidas, pero una limpieza privilegiada de toda la simulación puede eliminar el conjunto sin quedar bloqueada por el orden de las cascadas. Las pruebas verifican limpieza de llamadas con ramas anidadas; no se introduce una API de borrado ni una política de retención de producción.

`discovered_facts` almacena evidencia append-only, no una fila mutable de puntuación. Múltiples evidencias pueden mejorar procedencia; la evaluación reduce a un crédito máximo por fact en la ruta efectiva. Unicidad de fact/turno/procedencia evita duplicados de reintentos.

## 6. IA, jobs y evaluación — incorporación progresiva

| Tabla / dueño | Contenido | Invariantes / fase |
| --- | --- | --- |
| `evaluation_jobs` / evaluations | org, simulación/rama/versión/revisión/rúbrica, estado, intentos, disponibilidad, lease, error seguro y resultado JSONB | Implementado en 12; registro durable y resultado en una fila; clave única de destino, FK compuestas, RLS y columnas limitadas |
| `prompt_definitions` / integrations | org, ID, nombre, responsabilidad, archivo | Nombre único por organización; solo si se incorpora gestión de prompts tenant; actualmente recursos de código del 9 |
| `prompt_versions` / integrations | org, ID, definición, número, plantilla, hash, esquema de entrada/salida, fecha | Versión inmutable; único org/definición/número; condicionado a gestión tenant |
| `ai_runs` / observability | org, ID, operación, referencias opcionales a simulación/comando/job, proveedor, modelo, prompt, latencia, tokens entrada/salida, coste/moneda si disponible, estado, intento, error seguro | Todas las FK respetan org; tokens/latencia no negativos; desconocido es nulo; logs desde 9, almacenamiento consultable en 23 |
| Resultado de evaluación / evaluations | Rúbrica, hash de fuentes/escenario, scores, métricas, facts/procedencia, oportunidades, pérdida y evidencia semántica | JSONB tipado en `evaluation_jobs`; inmutable al completar. No se crean tres tablas sin consultas que las justifiquen |
| `audit_logs` / infraestructura de auditoría | org, ID, actor, acción, entidad, request ID, metadatos mínimos, fecha | Append-only durante retención; sin secretos ni transcript; 3 en adelante |

Los prompts actuales son recursos versionados del código: `ai_runs` conserva nombre/versión/hash, no el texto. El CHECK exige esos campos para LLM y que sean nulos para voz. `prompt_definitions`/`prompt_versions` y un editor tenant siguen sin implementarse; si se incorporan requerirán referencias compuestas y decisión propia. Organización nunca nullable; las operaciones sin tenant permanecen en logs operativos separados.

En el 9 los intentos de IA, incluidos fallidos, se registran como logs JSON operativos; las tres tablas de IA anteriores no están creadas. Replay conserva texto renderizado, eventos, discoveries y snapshots confirmados, sin regenerar. No almacena todavía el plan JSON original como registro separado. Al incorporar evidencia semántica y observabilidad durable se conservarán los resultados validados necesarios, bajo la misma política de datos; no es necesario duplicar el prompt completo con PII en cada ejecución.

Operaciones puramente de plataforma se registrarán en un log de plataforma separado si se implementan; no forzarles una organización ficticia ni relajar a nullable todas las auditorías de negocio.

### Persistencia efectiva del Checkpoint 12

Las revisiones `5018aa44f882` y `e43f1fc6dbb6` añaden `evaluation_jobs` y restringen lectura del worker a metadatos. El resultado se serializa/valida mediante contrato tipado, con métricas y evidencia en JSONB. Esta decisión acotada sustituye las tablas previstas `job_runs`, `evaluations`, `evaluation_metrics` y `evaluation_evidence` para este caso de uso; [ADR-007](decisions/ADR-007-evaluation-rubric-and-durable-jobs.md) explica las consecuencias. Las proyecciones de analytics se decidirán con sus consultas.

Destino inmutable: organización, simulación, rama final, escenario, revisión y rúbrica; solicitud solo tras cierre sin coach pendiente. Checks exigen forma de lease/resultado y máximo tres intentos. Guard rechaza modificación de destino o resultado terminal. Índice por estado/disponibilidad/reserva. Resultado y estado se confirman juntos; resultado tardío exige token/reserva vigente. No hay DELETE de runtime/worker; limpieza privilegiada del agregado de pruebas mantiene las FK.

Runtime solo SELECT/INSERT de jobs propios, según políticas de simulación. Worker solo SELECT de columnas de metadatos y UPDATE de columnas de ejecución/resultado en jobs abiertos. No lee globalmente `result`; fuentes SQL requieren job/token y lease vigente mediante RLS. Carece de Auth, BYPASSRLS, cambios de escenario/simulación y DELETE. La provisión local crea credencial separada, ignorada por Git. No hay vistas ni SECURITY DEFINER nuevos.

## 7. Extensiones modeladas, no anticipadas

| Concepto | Diseño previsto | Fase |
| --- | --- | --- |
| `candidate_invitations` / hiring | Org, email invitado, hash de token, expiración, aceptación/revocación, membresía candidata opcional; consumo único transaccional | 16 |
| `candidate_invitation_assignments` / hiring | Org, invitación y asignación; mismas organización/identidad tras aceptación | 16 |
| `simulation_shares` / simulations | Concesión interna a membresía, simulación, alcance y expiración; revocable | 19 |
| `great_moments` / coaching | Org, simulación/rama/turno, etiqueta SPIN/objeción, comentario, sugerencia IA y confirmación humana | 19 |
| `stored_assets` / integrations | Org, propietario, clave opaca, proveedor, MIME, tamaño, checksum, estado y retención; consentimiento/referencia para audio | 18 o primer uso real de Storage |
| Analytics | Primero consultas y proyecciones; agregados materializados solo después de medir | 14-15 y 23 |

Un benchmark reutiliza `assignments.scenario_version_id` y una clave de serie; cada repetición crea un intento. No exige duplicar escenarios ni una tabla de rankings. No habrá tablas de CRM, billing, vectores o SSO en estas primeras migraciones.

## 8. Índices orientados a consultas

| Consulta | Índice previsto |
| --- | --- |
| Organizaciones del usuario | Membresías `(user_id, status, organization_id)` |
| Miembros de la organización | Membresías `(organization_id, status, id)` |
| Catálogo de escenarios | Escenarios `(organization_id, archived_at)`; ordenar por título/ID en esta fase |
| Versiones de un escenario | Único `(organization_id, scenario_id, version_number)` |
| Facts y dependencias inversas | `(organization_id, scenario_version_id, id)` y `(organization_id, scenario_version_id, prerequisite_fact_id)` |
| Trabajo asignado | Asignaciones `(organization_id, participant_membership_id, due_at, id)` |
| Historial personal | Simulaciones `(organization_id, participant_membership_id, started_at DESC, id)` |
| Benchmark por versión | Simulaciones `(organization_id, scenario_version_id, participant_membership_id, started_at)` |
| Replay | Eventos `(organization_id, simulation_id, session_seq)` y turnos `(organization_id, simulation_id, branch_id, branch_turn_index)` |
| Recuperación de comandos | Parcial de comandos pendientes por `lease_expires_at`; unicidad por simulación |
| Recuperación de jobs | Parcial por `status, next_attempt_at, lease_expires_at`; único de idempotencia |
| Evaluaciones de una rama | Único `(organization_id, simulation_id, branch_id, revision)` |
| Auditoría | `(organization_id, created_at, id)` |

Las FK del lado hijo que no estén cubiertas por el prefijo de otro índice reciben índice explícito al crear la tabla. Evitar índices duplicados de PK/UNIQUE. No añadir GIN a cada JSONB ni particionar eventos antes de medir volumen y planes de consulta.

## 9. Migraciones, retención y comprobaciones

Alembic mantiene una sola historia de migraciones del esquema `pein`, incluidos roles/permisos/constraints/RLS. No hay una historia paralela de migraciones Supabase para esas tablas. Auth y Storage conservan su ciclo gestionado por Supabase. Los resets locales reaplican Alembic, el acceso mínimo a Auth y, si se solicita, la semilla reanudable.

Primeras fases: conexión y broker/worker (2), identidad/organización/RBAC/auditoría (3), escenario sellado (5), borrador del builder (6), motor y persistencia de intentos (7), WS (8), IA (9), coaching/rewind (11), jobs durables/evaluación (12), asignaciones (14-15). No se crean tablas futuras como cascarones.

Catálogos se archivan para impedir nuevos usos. Retención de transcripciones, comandos con texto, snapshots, ramas descartadas, ejecuciones IA, informes y audio se trata como un conjunto: borrar solo el transcript no elimina sus copias. El procedimiento de eliminación debe resolver referencias a evidencias, momentos y comparticiones, y purgar objetos de Storage de forma reintentable. Un log mínimo puede conservar constancia de la operación sin conservar el contenido eliminado. El detalle operativo y las políticas se validarán antes de producción.

Las garantías de identidad, organizaciones y escenarios cubren inserción cruzada rechazada por FK, dependencias encerradas en la versión, hijo añadido a versión sellada rechazado y rollback de publicación parcial. Los controles de intentos, ramas, referencias de turno e idempotencia de comandos/jobs que inicialmente se reservaban a fases futuras forman parte de las entregas 7–12 y de sus pruebas de simulación, coaching y evaluación. El estado actual se contrasta con las suites de integración y la [revisión final](PRODUCTION_READINESS.md), no con aquella lista de implementación futura.

## Persistencia efectiva — Checkpoint 23

Head `978759c72e9a` sobre `ff726b0aa334`: 34 tablas totales, 31 con RLS forzada y tres catálogos RBAC estáticos de sólo lectura. Las cifras de las entregas anteriores describen sus respectivos esquemas. `ai_runs` añade metadatos de intentos, nunca prompts/respuestas/audio. Referencias compuestas de organización a simulación/rama/job; `evaluation_jobs` incorpora UNIQUE(org,id) para esa FK. `command_id` es correlación sin FK porque un comando rechazado puede no confirmarse. Índices para tiempo/tenant, simulación, job y retención.

Runtime INSERT con contexto de organización y lectura sólo autorizada con `audit.read`/membresía activa; sin UPDATE/DELETE. Worker sólo INSERT de evaluación/probe con job/tenant/llamada/rama coincidentes, sin SELECT. Migrator observa FORCE RLS y sólo mantiene filas de la organización elegida anteriores a 30 días. Roles públicos sin grants; sin SECURITY DEFINER. Poda explícita de hasta 1000 filas, dry-run por defecto, conserva eventos recientes y de otro tenant. Detalle en [Observabilidad](OBSERVABILITY.md).

## Revisión final — Checkpoint 25

Head `c7e8b4d2a190` sobre `978759c72e9a`, sin tablas nuevas. Fija `search_path = pg_catalog, pg_temp` en los cinco guards invoker de evaluación/selección que lo heredaban de la sesión. Conserva cuerpos, RLS y grants. `alembic check` sin drift; upgrade completo sobre esquemas vacíos y downgrade/re-upgrade de esta revisión probados en destino aislado. Restauración SQL comparada con Auth, roles, extensiones y datos. El downgrade histórico completo a base no es un rollback operativo soportado. La [guía](INSTALLATION_AND_USER_GUIDE.md#7-copias-y-restauración) detalla también la restauración explícita de los grants de base y la separación entre metadatos y archivos Storage.
