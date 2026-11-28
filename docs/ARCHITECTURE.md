# Arquitectura de Pein

Fecha: 2026-11-01. Estado: Checkpoints 0-20 validados manualmente; 21 cerrado en `febfc0b` tras verificación técnica y aprobación de Xavier. Checkpoint 22 cerrado en `7261a54` con aprobación de Xavier tras verificación técnica. Checkpoint 23 cerrado en `00ad1c3` con aprobación de Xavier tras verificación técnica propia del agente. Checkpoint 24 cerrado en 474acc4 con CI aprobada y validación técnica delegada por Xavier el 2026-10-31. Checkpoint 25 cerrado técnicamente el 2026-11-01 tras la validación manual delegada solicitada por Xavier. Desarrollo del roadmap 0–25 completado en su alcance; entrega 25 autorizada por Xavier el 2026-11-01 para commit/push a origin/main. CI de la entrega y preparación del lanzamiento son condiciones de publicación del servicio.


## Benchmarking — Checkpoint 20

`analytics/domain/benchmarks.py` define la proyección `BenchmarkScenario` y agrupa progreso por versión y condiciones observadas. El caso de uso depende de `BenchmarkReader`; el adaptador SQL reutiliza contexto propio y validación de evaluaciones. Bootstrap inyecta el port, sin SQLAlchemy/FastAPI en dominio/aplicación. No hay nueva entidad persistida, dependencia o motor de llamadas.

Una CTE de linaje proyecta los límites efectivos de turnos/eventos para identificar modalidad y perfiles de voz/análisis, excluyendo ramas descartadas sin cargar el transcript. Se leen exclusivamente datos propios bajo RLS vigente. La nueva vista React es diferida y enlaza al briefing existente con versión explícita. El contrato de informe incorpora UUID de versión opcional y compatible con copias antiguas. Muestra cien intentos recientes y páginas de veinte. [ADR-014](decisions/ADR-014-version-specific-benchmark-progression.md).

## Aprendizaje compartido — Checkpoint 19

`learning/domain` define replays, borradores, referencias de turno y estados de moderación. `learning/application` coordina autorización y publicación mediante ports de origen/persistencia. Adaptadores SQL reutilizan el acceso propio y el lector de informes de equipo; bootstrap inyecta repositorios y el proyector de informes existente. Dominio y aplicación no importan FastAPI, SQLAlchemy ni proveedores. SRP separa proyección, curación y acceso; ISP mantiene ports por capacidad; DIP permite sustituir persistencia sin alterar el workflow.

La publicación materializa un `PostCallReport` inmutable: transcript/timeline/coach y evaluación completada disponible, sin estadísticas de voz. Las tablas privadas nuevas no amplían RLS de simulaciones o selección. El espectador recibe la copia autorizada, sin puertos de ejecución ni acceso al intento original. La referencia de un momento conserva turno y rama originales, incluso en turnos heredados tras rewind. Los controles SQL y de aplicación validan cita, ruta efectiva, contexto y revisión de moderación.

Frontend carga biblioteca y replay de forma diferida y reutiliza componentes de informe con etiquetas del participante. Consultas separadas por usuario/organización, `gcTime: 0` y respuestas `no-store`; sin caché privada PWA. La vista abierta comprueba acceso cada diez segundos y oculta los datos cuando se deniega. Las publicaciones son copias de curación del equipo: retirar la membresía del participante original no sustituye la retirada explícita del replay. Decisiones, permisos y retención conjunta en [ADR-013](decisions/ADR-013-internal-replays-and-editorial-moments.md).

## Voz — Checkpoint 18

`voice/domain` contiene tipos, límites y estadísticas puras; `voice/application` coordina autorización y ports STT/TTS/persistencia; infraestructura implementa HTTP compatible, fake, repositorio SQL y puente al runner. La API contiene contratos REST/WS y límites de transporte. Bootstrap inyecta adaptadores independientes. No entran HTTPX, SQLAlchemy ni FastAPI en dominio/aplicación.

`VoiceCallAccess` reutiliza autorización y reloj del runner; `TurnAttachmentPort` vincula captura y comando en la transacción de confirmación habitual. No existe un segundo motor de conversación. STT no confirma turnos; TTS sólo lee turnos PROSPECT confirmados y efectivos. El adaptador recibe exclusivamente su texto. Generación fuera de SQL, nueva transacción y reautorización después de esperar.

Una lease del mecanismo existente pausa el reloj durante STT/TTS, con deadline global de 25 segundos y TTL máximo de 30; al cancelar/error se libera. Revocación deja recuperación por TTL sin ampliar privilegios. Antes de reservar se comprueba caducidad. La grabación y revisión del usuario sí consumen tiempo de práctica.

SRP separa captura, transporte, workflow y adaptadores; ISP define contratos pequeños por capacidad; DIP permite sustituir proveedor y dispositivo; fake/compatible cumplen los mismos tipos sin cambios de motor. Frontend carga el panel de voz de forma diferida, utiliza puertos inyectables para probar su ciclo y libera los recursos al cancelar o salir. No hay dependencias nuevas.

`simulation_voice_segments` registra metadatos privados sin bytes. El informe propio añade una proyección opcional de duración de la ruta efectiva, con cobertura y modo fake explícitos. Conserva rúbrica, `EvaluationResult`, hashes y puntuación existentes; manager/hiring no reciben esa proyección. Decisiones completas y límites en [ADR-012](decisions/ADR-012-provider-agnostic-voice.md).

## 1. Discovery y alcance

Se inspeccionaron los archivos del repositorio, los archivos versionados, el estado y el historial de Git y los posibles `AGENTS.md` en el proyecto y sus directorios ascendentes. El punto de partida contiene únicamente `README.md` y `.git`, en `main`, con el commit `ea8e5b6` (`Initial commit`). No había cambios locales, código, manifests, configuración de hosting, pruebas ni instrucciones `AGENTS.md` aplicables.

El repositorio inicial no estaba literalmente vacío, pero no contenía aplicación. La especificación adjunta de Xavier es la fuente funcional de esta arquitectura. El Checkpoint 0 entregó exclusivamente documentación. El Checkpoint 1 incorpora el bootstrap descrito más abajo; el estado de implementación se mantiene en [PROGRESS](PROGRESS.md).

## 2. Forma del sistema

Monolito modular: un backend y una base de datos de negocio. API y worker serán procesos distintos del mismo código y versión desplegable. No se requieren microservicios, broker de eventos de dominio global ni event sourcing fuera de las simulaciones.

```mermaid
flowchart LR
    UI[React y PWA] -->|REST y WebSocket| API[FastAPI: presentación]
    UI -->|Login y sesión| AUTH[Supabase Auth]
    API -->|Verificar identidad| AUTH
    API --> APP[Casos de uso]
    APP --> DOMAIN[Reglas de dominio]
    APP --> PORTS[Ports de aplicación]
    PORTS --> SQL[Repositorios SQLAlchemy async]
    SQL --> DB[(PostgreSQL de Supabase)]
    PORTS --> STORAGE[Adaptador Storage]
    STORAGE --> BUCKET[Supabase Storage privado]
    PORTS --> AI[Adaptador LLM compatible con OpenAI]
    AI --> PROVIDER[Endpoint configurado o vLLM]
    PORTS --> JOBS[Adaptador de jobs]
    JOBS --> DB
    JOBS --> REDIS[(Redis)]
    REDIS --> WORKER[Worker Dramatiq]
    WORKER --> APP
    STUDIO[Supabase Studio local] --> DB
```

Las flechas anteriores representan comunicación en ejecución, no imports. React solo usa Supabase directamente para autenticación. Toda lectura o escritura de negocio pasa por FastAPI. Storage se usa a través de `StoragePort`; el navegador podrá usar una URL temporal únicamente después de que el backend autorice el recurso.

## 3. Límites de módulos

| Contexto | Responsabilidad y datos propios | Contrato hacia otros módulos | Primera fase |
| --- | --- | --- | --- |
| `identity` | Identidad local, vínculo con Supabase Auth, estado del usuario | Identidad verificada, sin decidir permisos de negocio | 3 |
| `organizations` | Organizaciones, membresías, roles y permisos | `AuthorizationPolicy`, contexto de organización validado | 3 |
| `prospects` | Productos, empresas y arquetipos reutilizables | Proyecciones para copiar al borrador del escenario | 5 |
| `scenarios` | Borradores, versiones, facts, grafo, objeciones y reglas | Brief público y versión sellada interna | 5 |
| `simulations` | Asignaciones, intentos, motor, turnos, estado, eventos y ramas | Replay autorizado, resultados y eventos confirmados | 7; asignaciones en 14-15 |
| `coaching` | Triggers explicables, intervenciones y momentos de aprendizaje | Política de intervención; solicita rewind al dueño de la simulación | 11; biblioteca en 19 |
| `evaluations` | Rúbrica, métricas, evidencias y revisiones de informes | Informe autorizado por intento y rama | 12 |
| `analytics` | Consultas de evolución personal y de equipo | Proyecciones de solo lectura | 14 |
| `hiring` | Invitaciones de candidatos, caducidad y batería de pruebas | Acceso restringido a asignaciones e informes permitidos | 16 |
| `integrations` | Adaptadores de IA, Storage y servicios externos; trazabilidad de ejecuciones | Implementaciones de ports, sin reglas comerciales | Según el consumidor; IA real en 9 |

`hiring` se añade explícitamente para que caducidades y procesos de selección no terminen dentro de autenticación. No se creará antes del Checkpoint 16. Inicialmente «equipo» significa miembros comerciales de una organización; subequipos y jerarquías no se implementarán sin una necesidad validada.

`shared` agrupa responsabilidades transversales del backend: salud y middleware HTTP en el bootstrap; después, contratos con varios consumidores como contexto verificado, reloj, transacciones, jobs y servicios externos. No será un almacén de lógica de negocio ni tendrá repositorios genéricos.

## 4. Dependencias y transacciones

```mermaid
flowchart TD
    PRESENTATION[Presentation] --> APPLICATION[Application y ports]
    APPLICATION --> DOMAIN[Domain]
    INFRASTRUCTURE[Infrastructure] --> APPLICATION
    INFRASTRUCTURE --> DOMAIN
    BOOTSTRAP[Bootstrap: composición explícita] --> PRESENTATION
    BOOTSTRAP --> INFRASTRUCTURE
```

- `domain` usa Python y tipos propios. No importa FastAPI, Pydantic, SQLAlchemy, Redis ni SDKs de IA.
- `application` coordina casos de uso, políticas y transacciones mediante interfaces explícitas. Sus DTO internos no son objetos ORM.
- Revisión final del 25: tres módulos de aplicación (`prospect`, `conversation_analyzer`, `semantic`) usan Pydantic para esquemas estrictos de respuestas IA y validación local. Es una dependencia explícita de validación en esa frontera, sin transporte ni acceso a persistencia; no se afirma que toda aplicación sea Python sin librerías. Los modelos de dominio siguen siendo Python puro y el I/O depende de `LLMPort`.
- `infrastructure` implementa esos contratos. `presentation` valida entradas con Pydantic v2 y serializa DTO públicos.
- `bootstrap` selecciona adaptadores y construye dependencias. La inyección de FastAPI queda en presentación/composición.
- Entre módulos se consumen contratos públicos, IDs o proyecciones. No se importan modelos ORM ajenos ni se escriben sus tablas desde otro módulo.
- Un caso de uso mantiene su unidad de trabajo. La publicación de una versión y el cierre de una simulación con el registro durable de evaluación deben ser atómicos.
- La API nunca mantiene una transacción SQL abierta durante una llamada LLM. Se reserva el comando, se realiza I/O externa y se confirma con control de revisión; [DOMAIN](DOMAIN.md) describe el protocolo.
- Cada petición, comando WebSocket y job tiene su propia `AsyncSession`. No se comparte entre tareas concurrentes, ni se mantiene una sesión durante toda la conexión WebSocket. Este uso sigue las restricciones de [SQLAlchemy async](https://docs.sqlalchemy.org/en/20/orm/extensions/asyncio.html#using-asyncsession-with-concurrent-tasks).

Para evitar ciclos, la aplicación de simulaciones define un `CoachPolicyPort`; composición conecta una implementación del módulo coaching. Evaluaciones recibe un `SimulationReplayPort` implementado sobre las consultas públicas de simulaciones. Analytics consulta proyecciones publicadas por los módulos; no es fuente de verdad de las puntuaciones.

### Aplicación de Clean Architecture y SOLID en el Checkpoint 1

La funcionalidad transversal de salud empieza en `shared/health`, con un archivo por responsabilidad. No necesita un módulo de negocio ni cuatro directorios vacíos para aplicar la dirección de dependencias:

```text
bootstrap/application.py -> health/api.py -> health/readiness.py
                        -> health/application_probe.py -> health/readiness.py
```

| Principio | Evidencia en el bootstrap |
| --- | --- |
| Responsabilidad única | Configuración, composición, logging, middleware HTTP, caso de uso y presentación están separados. En React se separan schema, API, hook, UI y página. |
| Abierto/cerrado | `create_app(probes=...)` admite nuevas comprobaciones sin modificar el caso de uso ni las rutas. Las conexiones reales se añadirán en el Checkpoint 2. |
| Sustitución de Liskov | `ApplicationProbe` y una comprobación de prueba cumplen el mismo contrato async y producen `DependencyStatus`; las pruebas verifican la sustitución y el resultado HTTP 503. |
| Segregación de interfaces | `ReadinessProbe` tiene una sola operación, `check()`. Los consumidores no requieren métodos de configuración o de ciclo de vida. |
| Inversión de dependencias | `CheckReadiness` depende de un `Protocol` y de dataclasses propias. Solo usa la biblioteca estándar; la app factory selecciona y conecta la implementación. |

Los DTO Pydantic pertenecen a la frontera HTTP. El frontend valida JSON desconocido con Zod antes de mostrarlo y TanStack Query gestiona el estado del servidor. El contrato mínimo de salud está escrito a mano y contrastado mediante E2E; la generación desde OpenAPI se incorporará con los contratos de negocio.

Esta revisión confirma la estructura y los comportamientos implementados en esta fase. El dominio, la persistencia, la autorización y los proveedores futuros todavía requieren implementación y verificación en sus checkpoints.

### Aplicación de Clean Architecture y SOLID en el Checkpoint 2

`CheckReadiness` y `ReadinessProbe` permanecen sin cambios y solo dependen de la biblioteca estándar. `DatabaseProbe` y `RedisProbe` adaptan las librerías externas al contrato propio. `BoundedProbe` añade timeout y convierte fallos de infraestructura en un estado explícito, con log seguro, sin capturar cancelaciones. `Infrastructure`, en composición, selecciona recursos por configuración y cierra sus pools durante el ciclo de vida de FastAPI.

Se conserva responsabilidad única por archivo: conexiones y sesiones, metadata, migraciones, aprovisionamiento, actor técnico y comprobación del worker. El contrato de disponibilidad sigue siendo pequeño y permite sustituir adaptadores; las pruebas cubren fallo, timeout, recuperación y cancelación. ORM, Redis y Dramatiq no entran en un dominio de negocio. No se introducen repositorios genéricos ni abstracciones de negocio sin consumidores.

SQLAlchemy usa engine async, pool limitado y sesiones independientes. Alembic utiliza otra credencial, metadata privada y filtros que excluyen schemas de Supabase. El rol runtime carece de privilegios administrativos y de BYPASSRLS. La tarea técnica Dramatiq se compone en el arranque del worker; el puerto de jobs de negocio y su registro durable se implementarán con sus consumidores. Las pruebas reales verifican conexiones, privilegios y persistencia. Esta revisión acredita lo implementado; la autorización multiempresa y sus políticas aún corresponden al Checkpoint 3 y posteriores.

### Aplicación de Clean Architecture y SOLID en el Checkpoint 3

`identity` verifica y traduce una identidad externa a un modelo propio; no decide permisos de organización. `organizations` posee roles, membresías y autorización tenant. Sus dominios son Python puro y sus casos de uso dependen de ports pequeños (`IdentityProvider`, repositorios de perfiles, autorización, organizaciones y miembros). Los adaptadores Supabase/JWKS y SQLAlchemy implementan esos contratos. Las rutas FastAPI y la app factory solo validan HTTP y componen dependencias.

La unidad de trabajo es una `AsyncSession` por petición autenticada. El contexto SQL de sujeto, sesión y organización se aplica con `SET LOCAL`; repositorios y política de aplicación usan el mismo límite transaccional. Crear organización, modificar membresía, proteger al último administrador y registrar auditoría se confirman o revierten juntos. Los bloqueos de organización y membresía hacen cumplir las invariantes también ante operaciones concurrentes.

| Principio | Evidencia en Identity y Organizations |
| --- | --- |
| Responsabilidad única | Verificación JWT, resolución de perfil, autorización, casos de uso de organización, persistencia SQL, esquemas HTTP y composición están separados. |
| Abierto/cerrado | Un proveedor de identidad o repositorio alternativo implementa el port correspondiente sin cambiar dominio ni rutas; los códigos de permisos amplían la política sin ramificar endpoints por rol. |
| Sustitución de Liskov | Fakes de tests y adaptadores reales cumplen los mismos protocolos async; las pruebas de casos de uso no necesitan FastAPI ni Supabase. |
| Segregación de interfaces | Los ports exponen operaciones concretas para perfil, acceso, organizaciones, miembros y soporte; no existe `GenericRepository` ni un servicio universal. |
| Inversión de dependencias | Dominio y aplicación no importan FastAPI, PyJWT, HTTPX ni SQLAlchemy. Bootstrap elige implementaciones y las inyecta explícitamente. |

El frontend separa proveedor de sesión, cliente Auth, cliente API, esquemas generados, componentes y páginas. TanStack Query incluye usuario y organización en sus claves y limpia la caché al cambiar identidad. Las rutas de cuenta y login se cargan de forma diferida. La sesión deliberadamente volátil y las respuestas `no-store` evitan persistir información privada en este checkpoint.

La autorización se aplica en tres capas complementarias: JWT y sesión activa, política de aplicación con roles/permisos actuales y RLS forzada con predicados tenant. Los tests de integración usan PostgreSQL y Supabase Auth reales para comprobar revocación, aislamiento y limpieza del pool. Esta estructura mantiene Clean Architecture y SOLID sin anticipar escenarios, simulaciones u otros módulos futuros.

### Aplicación de Clean Architecture y SOLID en el Checkpoint 4

El shell conserva una dirección de dependencias simple: `app` compone router, sesión, workspace y presentación; `features` contiene las páginas que conocen datos de negocio actuales; `shared` ofrece UI, errores y PWA sin importar features. `WorkspaceProvider` es el único punto que obtiene perfil, organizaciones y selección activa para el shell, de modo que cabecera y cuenta consumen el mismo estado en lugar de duplicar peticiones o reglas de selección.

`AppShell`, `AccessFrame`, `Sidebar`, `TopBar` y `MobileNavigation` tienen responsabilidades separadas. La navegación se describe como datos tipados y cada presentación decide qué subconjunto mostrar. Los estados `LoadingState`, `ErrorState` y `EmptyState` dependen solo de props; el límite global de error y el error de ruta evitan que un fallo de renderizado deje una pantalla en blanco. Las páginas futuras del menú son estados vacíos honestos, sin simular datos o capacidades aún no implementadas.

| Principio | Evidencia en el shell y sistema visual |
| --- | --- |
| Responsabilidad única | Sesión, workspace, navegación, composición de layout, estados de interfaz y ciclo PWA viven en componentes distintos. |
| Abierto/cerrado | Una ruta o destino nuevo se añade a la definición de navegación y al router sin cambiar la mecánica del sidebar o la barra móvil. |
| Sustitución de Liskov | Los componentes compartidos aceptan contenido y callbacks explícitos; loading, error y vacío pueden usarse en cualquier feature sin contratos ocultos. |
| Segregación de interfaces | El contexto de workspace expone perfil, organizaciones, selección y recarga necesarias; la UI compartida recibe props pequeñas. |
| Inversión de dependencias | Las páginas consumen `useWorkspace` y el cliente API existente; detalles de Supabase permanecen en Auth y los detalles del service worker en el adaptador PWA. |

Los tokens CSS centralizan color, tipografía, espaciado, foco, radios y elevación. Los layouts usan HTML semántico, enlace de salto, foco visible, labels, `aria-current`, `aria-live`, safe areas y reducción de movimiento. El shell cambia de sidebar a navegación inferior bajo 768 px y mantiene el contenido desplazable sin desbordamiento horizontal.

La base PWA usa `vite-plugin-pwa` con registro bajo demanda, manifiesto `standalone`, iconos normales/maskable y precaché del shell estático. La aplicación muestra instalación, disponibilidad offline y actualización como eventos explícitos. No existe persistencia de TanStack Query ni estrategia runtime para `/api`; los datos privados continúan en memoria y requieren red. El endurecimiento multidispositivo, caching y fallback de producción sigue asignado al Checkpoint 21.

### Aplicación de Clean Architecture y SOLID en el Checkpoint 5

`prospects` posee el arquetipo reutilizable `ProspectPersona`; `scenarios` posee `Scenario`, `ScenarioVersion`, brief público, dificultad, facts, dependencias y objeciones. La versión importa únicamente el valor de dominio `PersonaProfile` para guardar su snapshot. Editar después el catálogo no cambia el objeto sellado ni su huella. Condiciones y agregados son Python puro, inmutables y no importan SQLAlchemy, FastAPI ni Supabase.

Aplicación expone dos ports pequeños: `ProspectPersonaRepository` para el catálogo y `ScenarioRepository` para identidades y versiones. Los adaptadores `SqlProspectPersonas` y `SqlScenarios` traducen esos contratos a SQLAlchemy Core. La composición de metadata registra ambos módulos; Alembic sigue siendo el único dueño de la historia del esquema. El builder coordina esos contratos sin convertir ninguno en un repositorio genérico.

| Principio | Evidencia en prospects y scenarios |
| --- | --- |
| Responsabilidad única | Persona reutilizable, agregado sellado, lenguaje de condiciones, codecs JSONB, tablas y repositorios están separados por motivo de cambio. |
| Abierto/cerrado | Nuevas condiciones permitidas se añaden al tipo discriminado y su codec; un adaptador de persistencia alternativo implementa el port sin cambiar las invariantes. |
| Sustitución de Liskov | Los ports describen efectos async observables; un fake en memoria puede sustituir al adaptador PostgreSQL en los futuros casos de uso. |
| Segregación de interfaces | El catálogo de personas y las versiones de escenario tienen interfaces distintas; ningún consumidor recibe operaciones ajenas. |
| Inversión de dependencias | Dominio y ports no dependen del repositorio SQL; infraestructura depende de modelos y contratos internos. |

La publicación se ensambla dentro de una transacción como versión no sellada, añade facts, dependencias y objeciones, y cambia `sealed` al final. El dominio impide claves duplicadas, ciclos, referencias externas, contradicciones inválidas y configuraciones fuera de rango. PostgreSQL añade FK tenant compuestas, checks, RLS forzada, un trigger diferido que impide confirmar una versión incompleta y triggers que bloquean cualquier mutación posterior. Las pruebas reales recorren round trip, aislamiento entre organizaciones, falta de permiso, FK cruzada y rechazo de manipulación privilegiada.

### Aplicación de Clean Architecture y SOLID en el Checkpoint 6

El dominio incorpora `ScenarioDraft`, `ScenarioStatus` y la conversión validada a `ScenarioVersion`. El borrador permite guardar un estado intermedio del formulario; la operación de publicación valida el agregado completo y produce un valor sellado. Ninguno de estos tipos importa FastAPI, Pydantic, SQLAlchemy o React.

`ScenarioBuilder` es el caso de uso de aplicación que coordina autorización, catálogo, borrador, publicación, archivo y auditoría mediante ports. La capa API traduce peticiones Pydantic a cambios de aplicación y respuestas públicas; `SqlScenarios` implementa persistencia, revisión optimista y bloqueo para asignar el siguiente número de versión. Cada petición usa una sola transacción y la publicación conserva el sellado atómico del Checkpoint 5.

| Principio | Evidencia en el Scenario Builder |
| --- | --- |
| Responsabilidad única | Dominio valida borradores/versiones; aplicación orquesta; API adapta HTTP; repositorio traduce SQL; el frontend separa API, tipos, validación y páginas. |
| Abierto/cerrado | Un adaptador alternativo puede implementar `ScenarioRepository`; nuevas secciones visuales consumen el contrato del borrador sin cambiar la mecánica de publicación. |
| Sustitución de Liskov | El caso de uso depende de efectos async definidos por el port y las pruebas pueden sustituir PostgreSQL por dobles que respeten el mismo contrato. |
| Segregación de interfaces | Las operaciones de escenario expresan catálogo, borrador, versión y bloqueo concretos; la UI consume funciones de API acotadas en vez de un cliente universal. |
| Inversión de dependencias | Aplicación conoce ports y valores de dominio; bootstrap inyecta SQLAlchemy y FastAPI sin invertir esa dirección. |

En React, biblioteca y editor se cargan de forma diferida. Las claves de TanStack Query incluyen usuario, organización y escenario; cambiar de identidad o tenant no reutiliza un borrador anterior. La validación del grafo en cliente ofrece feedback inmediato, mientras el backend sigue siendo la autoridad antes de guardar o publicar. La preview usa exclusivamente la proyección pública y omite facts, dependencias y estado privado.

La revisión del borrador implementa control de concurrencia optimista: un guardado con una revisión antigua recibe conflicto y no sobrescribe cambios. La publicación bloquea el escenario para numerar versiones en orden, vuelve a validar el snapshot y registra auditoría en la misma unidad de trabajo. Archivar impide editar o publicar hasta restaurar el escenario.

### Aplicación de Clean Architecture y SOLID en el Checkpoint 7

`SimulationEngine` es un servicio de dominio puro. Recibe una versión sellada y valores inmutables, aplica condiciones, dependencias, cambios de estado, objeciones, hechos, resultados y point of no return, y devuelve eventos y snapshots sin importar FastAPI, SQLAlchemy, Supabase ni ningún SDK de IA. `SimulationRunner` orquesta autorización, versión, analizador, agente de prospecto, persistencia y auditoría mediante ports explícitos.

`ConversationAnalyzer`, `ProspectAgent` y `SimulationRepository` son contratos separados. `FakeLLMAdapter` implementa los dos primeros métodos sin red y con guiones deterministas; `SqlSimulations` implementa persistencia tenant, compare-and-swap de revisión, idempotencia y replay. El fake no recibe el escenario completo: `ProspectContext` solo contiene brief, persona, estado y facts que el motor autorizó para ese turno.

| Principio | Evidencia en simulations |
| --- | --- |
| Responsabilidad única | El motor decide transiciones; el runner coordina casos de uso; el fake adapta contratos; serialización y repositorio traducen persistencia. |
| Abierto/cerrado | Un analizador o agente real puede sustituir al fake mediante los ports sin cambiar las reglas del motor. |
| Sustitución de Liskov | Las pruebas ejecutan la misma orquestación con repositorios en memoria y PostgreSQL, y con un fake que respeta los contratos async. |
| Segregación de interfaces | Analizar, responder y persistir son interfaces distintas; ningún agente recibe operaciones administrativas o SQL. |
| Inversión de dependencias | Aplicación depende de protocolos y dominio; bootstrap selecciona SQLAlchemy y el fake sin introducirlos en las reglas. |

La revisión esperada evita confirmar un turno sobre estado obsoleto y el ID del comando devuelve el recibo persistido en reintentos idénticos. Turnos, eventos, snapshot previo, facts descubiertos y estado actual se guardan atómicamente. PostgreSQL refuerza la rama activa, el alcance tenant, la procedencia de facts y las formas terminales. RLS restringe cada llamada y sus hijos a su participante; los roles de Data API no tienen privilegios.

### Aplicación de Clean Architecture y SOLID en el Checkpoint 8

`TrainingCatalog` prepara una proyección pública de escenarios publicados; `SimulationRunner` sigue concentrando el inicio, turno, vencimiento, cierre y replay autorizados. `SimulationEngine.expire_call` decide el resultado temporal con valores de dominio y un instante suministrado, sin conocer WebSocket ni SQL. Los esquemas de `simulations/api` exponen únicamente brief público, estado visible y turnos confirmados. FastAPI administra transporte y una transacción corta por operación; la conexión WebSocket no retiene una sesión SQL abierta.

El frontend separa catálogo, briefing, llamada, cliente API y conexión en `features/simulations`. Las claves de TanStack Query incorporan identidad, organización y recurso. La ruta de llamada usa un marco propio y conserva la entrada visible en móvil; al reconectar vuelve a consultar el estado confirmado. El fake implementa los mismos ports que consumirá el proveedor del Checkpoint 9. Esto preserva responsabilidad única, sustitución e inversión de dependencias sin introducir reglas comerciales en componentes o controladores.

### Aplicación de Clean Architecture y SOLID en el Checkpoint 9

`ai/application/contracts.py` define `LLMPort` y valores de petición, prompt, uso y resultado, sin HTTPX ni SDK. `ai/infrastructure/compatible.py` implementa el transporte; `fake.py` ofrece la alternativa determinista. `simulations/application/prospect.py` traduce el contexto autorizado a un plan y valida su significado; `SimulationEngine` sigue siendo puro y no conoce al proveedor. La composición y vida del cliente residen en `bootstrap/ai.py`.

| Principio | Evidencia del Checkpoint 9 |
| --- | --- |
| Responsabilidad única | Transporte, validación del plan, reglas del motor, coordinación del turno y persistencia están separados. |
| Abierto/cerrado | Otro transporte puede implementar `LLMPort` sin modificar la barrera factual ni las reglas de simulación. |
| Sustitución de Liskov | Fake y adaptador HTTP devuelven el mismo resultado tipado; el agente consume ambos sin objetos del proveedor. Tests verifican contratos y errores seguros. |
| Segregación de interfaces | `LLMPort.complete`, `ProspectAgent.respond` y operaciones de reserva/persistencia son contratos específicos; el modelo no recibe SQL ni administración. |
| Inversión de dependencias | Aplicación conoce ports y dominio; bootstrap inyecta HTTPX y SQLAlchemy. Ningún import de infraestructura entra en el motor. |

El cambio de orquestación respecto al 7-8 es necesario para I/O externo: `SimulationTurnWorkflow` reserva en una transacción, genera después del commit y confirma en otra, revalidando Auth, permisos, UUID de reserva y revisión. El método de conveniencia `SimulationRunner.take_turn` se conserva para pruebas deterministas; el WebSocket usa el workflow. Las pruebas reales comprueban que no existe una conexión runtime `idle in transaction` durante la espera del proveedor.

`simulation_turn_leases` tiene RLS forzada y FK tenant al intento. `excluded_seconds` y los intervalos de reserva mantienen el reloj efectivo y permiten recuperar un proceso interrumpido. La migración corrige también el trigger diferido de rama: consulta la fila final al commit, porque acumular tiempo y cerrar dentro de la misma transacción produce varias versiones de `NEW`; mantiene la invariante y los privilegios del invocador.

El frontend consume `provider_mode` y las exclusiones públicas del reloj. Una reconexión con generación pendiente usa `sync` para recuperar estado confirmado sin emitir una segunda petición al proveedor. No recibe configuración, claves, contexto privado o plan interno.

### Aplicación de Clean Architecture y SOLID en el Checkpoint 10

`conversation_rules` pertenece al dominio: funciones puras, valores inmutables, sin SQL, Pydantic o SDK. `HybridConversationAnalyzer` pertenece a aplicación y combina esas reglas con propuestas de `LLMPort`, validando esquema, cita, confianza y alcance. `analysis_context` minimiza datos; `observe_prospect` fundamenta pain con contenido sellado ya renderizado. El motor decide estado, elegibilidad y resultado; el analizador no desbloquea ni puntúa por su cuenta.

| Principio | Evidencia del Checkpoint 10 |
| --- | --- |
| Responsabilidad única | Reglas, contexto, propuesta semántica, evidencia del prospecto, motor, workflow y persistencia tienen funciones separadas. |
| Abierto/cerrado | Otro `ConversationAnalyzer` o `LLMPort` puede implementar los contratos sin modificar SQL ni la proyección pública. |
| Sustitución de Liskov | Reglas, fake y proveedor compatible producen `TurnObservation`/resultados tipados; los tests inyectan análisis válidos, lentos e inválidos. |
| Segregación de interfaces | `ConversationAnalyzer.analyze` y `ProspectAgent.respond` reciben contextos distintos y no tienen acceso a repositorios. |
| Inversión de dependencias | Bootstrap inyecta el port compartido; aplicación no importa adaptadores HTTP/SQL y el dominio no importa aplicación. |

La reserva del 9 se conserva, pero la preparación transaccional usa una observación neutra para validar el comando. Después del commit, el workflow analiza y reconstruye el candidato desde el estado original mediante `apply_observation`, antes de pedir respuesta. Ambas operaciones comparten el deadline; el tiempo excluido cubre las dos. Se vuelve a autorizar al confirmar. La integración verifica ausencia de `idle in transaction` durante análisis y respuesta, rollback ante fallo de análisis y un único par de operaciones ante un comando repetido.

`TurnAnalyzed` y `AnalysisEvidence` se guardan atómicamente en los eventos privados existentes con cita/offsets y turno causal. Se aprovechan RLS, FK e inmutabilidad ya validadas: sin tabla nueva, migración ni ampliación del payload público. El replay conserva evidencia y no regenera. No se ha alterado la UI ni anticipado coach, evaluación o informe.

Se corrigen tres decisiones del motor: `UNKNOWN` no impone una penalización de no-pregunta; una pregunta abierta sin discovery reinicia esa racha sin ganar relevancia; una objeción no se resuelve sin evidencia de que se atendió. Pain que cualifica exige una descripción privada de problema realmente revelada; los hechos públicos y ruido no satisfacen ese criterio. Los coeficientes del motor se conservan; reglas y prompt de análisis tienen versión propia. La evidencia de arquitectura no implica precisión lingüística perfecta: [Checkpoint 10](checkpoints/CHECKPOINT-10.md) registra límites y verificaciones.

### Aplicación de Clean Architecture y SOLID en el Checkpoint 11

`coaching/domain` contiene valores independientes de transporte y persistencia, reglas conservadoras de afirmación, política de intervención y transiciones de pausa/continuación/rewind. Solo importa valores y funciones puras de simulación y escenario; no conoce SQL, FastAPI ni proveedores. Los contratos de coach compartidos no importan simulación, evitando ciclos de importación. `SimulationRunner` consume `CoachPolicyPort`; bootstrap inyecta la función pura `intervene`. La versión sellada permanece dentro del servidor para reconocer un tema no contrastado; no se envía al modelo ni se incluye en la explicación.

| Principio | Evidencia del Checkpoint 11 |
| --- | --- |
| Responsabilidad única | La política detecta y explica; `CoachingService` autoriza y coordina; `effective_replay` selecciona el linaje; SQL conserva y verifica; `CoachPanel` presenta las acciones. |
| Abierto/cerrado | Otra política puede implementar `CoachPolicyPort` sin modificar generación, reglas comerciales ni transportes. |
| Sustitución de Liskov | La función inyectada cumple la firma tipada; valores y transiciones se prueban sin infraestructura y las mismas decisiones se verifican con PostgreSQL. No se afirma equivalencia de cualquier política futura sin sus pruebas. |
| Segregación de interfaces | `CoachingRepository` ofrece solo recibos, intervención, snapshot y confirmación; no amplía cada agente con SQL o administración. `SqlSimulations` implementa ambos contratos sobre la misma transacción. |
| Inversión de dependencias | Aplicación utiliza protocolos y dominio; bootstrap elige política y adaptador SQL. API trabaja con contratos de request, sin sesiones SQL expuestas. |

Una intervención se confirma con el turno y su snapshot. Una acción bloquea la fila de simulación, revalida permisos/revisión y comprueba reservas de proveedor. Resolver la intervención, archivar el estado descartado, marcar padre, insertar hija, cambiar puntero, registrar eventos/recibo y auditar ocurren en una transacción. UUID más hash evitan duplicados; un contenido distinto o revisión obsoleta produce conflicto.

El rewind reutiliza el prefijo confirmado sin copiar filas. La proyección pública y los contextos de ambos agentes excluyen sufijos descartados; el replay privado conserva turnos, evidence, discoveries y snapshots originales. La revisión y secuencia de eventos nunca retroceden. Se documentan reloj y contadores en [ADR-006](decisions/ADR-006-coach-pause-and-practice-time.md), junto al linaje de [ADR-005](decisions/ADR-005-sealed-scenarios-and-rewind.md).

El frontend mantiene UUID de acción para recuperar una respuesta fallida, muestra el modo solicitado mientras espera, bloquea acciones incompatibles y recupera la sesión ante un conflicto de revisión. Tras reintentar deja el texto original en el editor; el participante debe reformularlo. La vista de llamada conserva el timer congelado y un panel accesible desplazable en móvil. No se añaden dependencias, scoring ni jobs de evaluación.

## 5. Stack y dependencias por fase

| Área | Propuesta | Momento |
| --- | --- | --- |
| Backend | Python moderno, `uv`, FastAPI, Pydantic v2, Uvicorn | 1 |
| Calidad Python | Ruff, mypy en modo estricto, pytest; httpx y soporte async cuando se necesiten | 1 en adelante |
| Persistencia | SQLAlchemy 2.x async, psycopg 3, Alembic, PostgreSQL local de Supabase | 2 |
| Frontend | React, TypeScript `strict: true`, Vite, React Router, TanStack Query | 1 |
| Formularios | React Hook Form y Zod | Primer formulario que los necesite |
| UI | Tailwind CSS, shadcn/ui o equivalentes accesibles | 4 |
| Estado local | Estado de React; Zustand solo si el estado compartido de interacción lo justifica | Según necesidad |
| Calidad frontend | ESLint, formateador, Vitest, React Testing Library; Playwright para flujos E2E | 1; E2E según flujo |
| PWA | vite-plugin-pwa, manifest, iconos, actualización y fallback | 4; endurecimiento en 21 |
| Infra local | Supabase CLI y Docker; Redis y worker Linux en Docker | 2 |
| Jobs | Dramatiq, Redis y middleware AsyncIO; registro durable en PostgreSQL | Broker/worker en 2; registro durable y consumidores pesados en 12 |
| IA | FakeLLM primero; adaptador compatible con OpenAI mediante `LLMPort` | 7 y 9 |
| Voz | STT y TTS detrás de ports; audio opcional | 18 |

Las versiones exactas y lockfiles se fijan al incorporar cada dependencia. Se usan `backend/uv.lock` y un único `package-lock.json` para el workspace y Supabase CLI. Persistencia y broker están incorporados desde el Checkpoint 2; el sistema visual y la base PWA desde el 4. Los formularios se incorporan cuando los necesita cada feature. Zod valida la respuesta de salud. No se ha seleccionado ningún modelo de IA.

## 6. Estructura futura

Este árbol describe el destino. El bootstrap ya crea `backend/app/bootstrap`, `backend/app/shared`, tests, frontend, infra y docs; los módulos y capas restantes se crearán cuando exista una responsabilidad concreta.

```text
backend/
  app/
    bootstrap/                 # app factory, configuración, composición API/worker
    modules/
      identity/
      organizations/
      prospects/
      scenarios/
        domain/                # escenario, versión, facts, reglas e invariantes
        application/           # publicar, consultar; ports semánticos
        infrastructure/        # repositorio y mappers SQLAlchemy
        presentation/          # rutas y esquemas públicos/privados separados
      simulations/
      coaching/
      evaluations/
      analytics/
      hiring/                  # solo a partir de su checkpoint
      integrations/
    shared/
  migrations/                  # Alembic, una historia del esquema de negocio
  tests/
    domain/
    application/
    integration/
    api/
frontend/
  src/
    app/                       # providers, router, arranque
    pages/                     # composición de páginas
    widgets/                   # shell y regiones compuestas
    features/                  # auth, scenario-builder, simulation, coach...
    entities/                  # modelos y presentación reutilizables
    shared/                    # UI básica, API generada, estilos y configuración
  e2e/
infra/                         # configuración local; sin secretos
docs/                          # arquitectura, dominio, progreso y ADRs
```

No se crearán `utils.py`, `helpers.py`, `services.py`, contenedores de servicios globales ni `GenericRepository<T>`. `ScenarioRepository` y `SimulationRepository` expondrán operaciones del dominio. Un módulo pequeño puede empezar con un archivo por capa.

## 7. Contratos de API y tiempo real

REST de negocio bajo `/v1` en FastAPI, expuesto por Vite como `/api/v1` en desarrollo. `/health` comprueba que el proceso vive y `/ready` las dependencias necesarias para el modo configurado. OpenAPI genera tipos TypeScript; los recursos de fases futuras se añaden cuando existen.

Cada operación de organización requiere identidad y membresía vigentes. El selector o cabecera `X-Organization-ID` solo expresa la organización solicitada; el servidor construye el contexto autorizado. Errores estructurados con código, mensaje seguro y `request_id`; paginación y filtros acotados.

El Checkpoint 8 añade `GET /v1/organizations/{organization_id}/training`, briefing por escenario, inicio de simulación, lectura de sesión y cierre por REST. `/v1/organizations/{organization_id}/simulations/{simulation_id}/live` transporta `turn` con UUID y revisión esperada; responde `ready`, `session`, `error` o `pong`. El 9 añade `sync`, reserva durable y confirmación posterior a la generación. El bloqueo y compare-and-swap del repositorio resuelven envíos concurrentes entre pestañas; un comando idéntico devuelve su resultado confirmado.

El WebSocket exige un Origin de la lista explícita y recibe el access token como primer mensaje dentro de diez segundos, nunca en URL. Se verifica antes de entregar datos; cada comando y reconexión crea una transacción nueva que comprueba sesión, membresía y permisos actuales. El 22 conserva el bearer en el primer frame y aplica caducidad durante la conexión, con cuotas compartidas y errores acotados; la alternativa de ticket de un uso se revisa en ADR-016 sin añadir otro protocolo de credenciales. El token actual se transmite únicamente por WSS en producción.

Briefing, mensajes en vivo y recuperación proyectan solo brief público, hipótesis propia, transcript confirmado y desenlace. No incluyen facts ocultos, snapshots, eventos ni estado interno del prospecto. El informe posterior completo pertenece al Checkpoint 13. Las respuestas HTTP privadas llevan `Cache-Control: no-store`.

## 8. Frontend, pantallas y PWA

`app -> pages -> widgets/features -> entities/shared` será la dirección normal de composición. UI, hooks, API, schemas y estado local se separarán dentro de cada funcionalidad cuando crezcan. TanStack Query gestionará datos del servidor con claves que incluyan usuario y organización; al cambiar de organización o cerrar sesión se limpiarán consultas y conexiones.

Pantallas previstas: Login, Home, Training, Scenario library, Scenario detail, Pre-call briefing, Simulation, Post-call evaluation, History, Personal analytics, Team, Team member detail, Scenario builder y Organization settings. Se incorporan según [ROADMAP](ROADMAP.md), no todas en el shell inicial.

En móvil: navegación compacta, simulación a pantalla completa, transcript legible, entrada inferior que respete teclado y safe areas; micrófono solo en la fase de voz. En escritorio: navegación lateral y contenido con jerarquía, tablas y gráficos cuando ayuden. Estados de carga, vacíos, error y reconexión son parte del flujo. HTML semántico, teclado, foco visible, labels, contraste y reduced motion son criterios de aceptación.

Desde el Checkpoint 4, el service worker precachea solo el shell y recursos estáticos públicos. `/api` queda fuera del fallback de navegación y no existe caché runtime de respuestas. No hay inferencia offline, cola offline de turnos, caché persistente de informes, JWT ni datos de candidatos. La actualización se ofrece de forma explícita y podrá posponerse; instalación y comportamiento real en iOS, Android y tablet se endurecerán en el Checkpoint 21.

## 9. Entorno local, jobs y observabilidad

Supabase CLI controla PostgreSQL, Auth, Storage, Studio y Mailpit local. Redis y el worker arrancan mediante Docker Compose sin duplicar PostgreSQL. El task runner Node coordina `dev:infra`, migraciones, verificación y parada desde PowerShell. Los datos persisten en volúmenes. [Infraestructura](../infra/README.md) detalla puertos, credenciales, healthchecks y la limitación de enlace de red observada en Docker Desktop.

Dramatiq se elige por su modelo de actores, broker Redis y reintentos; los actores async requieren middleware AsyncIO. API y worker compartirán casos de uso y tendrán pools de base de datos propios. Jobs durables, idempotencia, fallos y recuperación se detallan en [ADR-004](decisions/ADR-004-redis-jobs.md). Las respuestas interactivas del prospecto no pasan por la cola de evaluación pesada.

Desde el bootstrap: logs estructurados, request/correlation ID, errores seguros y métricas básicas. Desde el motor: simulation ID y branch ID. Desde IA: prompt/modelo, latencia, uso y estado. No loguear tokens, transcripciones ni facts por defecto. El 23 añade contratos de observación/error y adaptador JSON local; no necesita un exporter remoto. OTel/Langfuse/Sentry pueden adaptarse después con una decisión de operación/privacidad propia.

## 10. Verificación prevista

| Nivel | Casos que deben protegerse | Fase |
| --- | --- | --- |
| Dominio | Inmutabilidad, grafo, desbloqueo, fracaso, pain y pesos | 5 y 7 |
| Aplicación | Transacciones, idempotencia, doble envío, pausas y rewind | 7, 8 y 11 |
| Persistencia real | FK compuestas, RLS, restricciones, rollback y migraciones | 2 en adelante |
| API/WS | JWT, acceso cruzado, fuga de hechos, reconexión y expiración | 3 y 8 en adelante |
| IA | Contratos estructurados, evidencia y fallo seguro con FakeLLM | 9 y 10 |
| Evaluación | Fórmulas, hechos regalados, ramas y revisiones | 12 |
| UI/E2E | Formularios, llamada, informe, teclado y móvil | Por funcionalidad |
| PWA | Instalación, offline, updates y ausencia de caché privada | 4 y 21 |

Pruebas de PostgreSQL usarán PostgreSQL real, no SQLite como sustituto de RLS y constraints. La suite ordinaria nunca hará llamadas LLM reales. CI completa y builds de contenedor corresponden al Checkpoint 24; las verificaciones locales se ejecutan en cada fase desde el bootstrap.

## 11. Decisiones para revisar

Revisar especialmente la respuesta factual restringida, la semántica del rewind, la matriz de permisos, la fórmula de extracción propuesta y el uso de sesiones frontend en memoria. Se documentan con sus límites en [DOMAIN](DOMAIN.md), [AI_ARCHITECTURE](AI_ARCHITECTURE.md) y [SECURITY](SECURITY.md). No hay dependencia de una decisión de interfaz visual para validar esta arquitectura.

## Aplicación de Clean Architecture y SOLID en el Checkpoint 12

Dominio de evaluations: valores inmutables, scoring y explicación de condiciones sin FastAPI, SQLAlchemy, Pydantic o proveedor. La función pura reduce replay/versiones del dominio y reutiliza `effective_replay`, `condition_matches` y el contador público de palabras. Esa extracción mínima del contador en simulations conserva el algoritmo del analizador y evita dos medidas distintas.

Application separa autorización/solicitud, evaluación semántica y workflow. Ports segregados: `EvaluationRepository`, `EvaluationWorkRepository`, `SemanticEvaluationPort` y `JobQueuePort`. SQL, Redis/Dramatiq y proveedor se inyectan desde bootstrap. API solo transforma contratos y llama al caso de uso; worker solo compone transacciones/adaptadores. No hay LLM en dominio ni trabajo pesado en HTTP.

| Principio | Evidencia |
| --- | --- |
| SRP | Scoring objetivo, oportunidades, validación de citas, repositorio y dispatcher separados |
| OCP | Nueva operación/prompt sobre LLMPort; nueva rúbrica futura mantiene resultados previos |
| LSP | Fake y compatible respetan LLMPort; juicios y cola aceptan dobles en pruebas |
| ISP | Solicitud/lectura de usuario separadas de claim/confirmación de worker |
| DIP | Workflow depende de ports y factoría de transacciones; no importa SQL o Dramatiq |

La primera evaluación utiliza una fila `evaluation_jobs` con resultado JSONB tipado, en lugar de crear cuatro tablas previstas sin consultas. El cierre y la solicitud son operaciones separadas para no evaluar mientras puede haber rewind. Desde el 13, la UI solicita el job al abrir el informe. Adaptación acotada documentada en [ADR-007](decisions/ADR-007-evaluation-rubric-and-durable-jobs.md) y [ADR-004](decisions/ADR-004-redis-jobs.md).

## Aplicación de Clean Architecture y SOLID en el Checkpoint 13

`PostCallReports` depende exclusivamente de los ports de simulaciones, escenarios, organizaciones y evaluación. Autoriza al participante, verifica cierre/coach y coherencia del resultado con rama, revisión y contenido sellado. Las funciones puras `report_turns`, `report_timeline` y `state_points` proyectan el replay efectivo a valores inmutables. No exponen snapshots, condiciones privadas o payloads de análisis sin filtrar. La composición de FastAPI registra el endpoint; no se añade SQL ni lógica LLM al controlador.

El frontend carga la ruta de informe de forma diferida. API, tipos/citas, estado de consulta, puntuaciones, conversación, gráfico y aprendizaje se separan dentro de `features/reports`. Las claves de consulta contienen usuario, organización y simulación; el estado local se reinicia al cambiar de informe. Consulta y solicitud de evaluación conservan sus responsabilidades distintas; el polling solo actúa en PENDING/RUNNING.

SRP: autorización, proyección y componentes especializados. OCP: utiliza los ports/rúbrica existentes sin cambiar el motor. LSP: contratos reales y dobles de prueba admiten el mismo caso de uso. ISP: solo usa lectura/solicitud del repositorio de usuario. DIP: dominio sin framework y aplicación sin SQL/Redis/proveedor. No hay nuevas dependencias, tablas, migraciones o refactors de fases aprobadas.

## Dashboard propio — Checkpoint 14

El módulo `analytics` mantiene modelos inmutables y funciones puras de agregación en `domain`. `ReadSdrDashboard` reautoriza `simulation.read_own`, valida filtros y compone el port segregado `ParticipantAnalytics`. El adaptador SQL aplica organización y membresía propias, reutiliza los contextos RLS existentes y consulta versiones/evaluaciones sin cargar eventos, transcripts o snapshots. Bootstrap inyecta el adaptador; FastAPI únicamente recibe filtros y entrega el DTO. No modifica la rúbrica ni ejecuta trabajos o proveedores.

Las series separan rúbrica, asistencia, estado semántico, proveedor y modelo. Las comparaciones iniciales añaden identidad exacta de versión; null mantiene N/A y sólo feedback aceptado con cita genera una debilidad semántica. SPIN agregado muestra su denominador real. Medias entre escenarios distintos son descriptivas; no se presentan como benchmark causal.

Histórico paginado de 20 filas e índice `(organization_id, participant_membership_id, started_at, id)`. Agregación limitada a las 500 prácticas recientes del intervalo, con aviso de muestra y total real. Intervalos de hasta 366 días y páginas hasta 10.000. No hay caché global. La consulta frontend incluye usuario/organización/filtros, se elimina al desmontar y oculta incluso opciones de escenario si falla la reautorización.

Asignaciones de lectura propias, persistidas por versión sellada; creación/cancelación desde el manager en el 15. Una extensión opcional de `TrainingCatalog.briefing` conserva la selección anterior por defecto y permite abrir la versión exacta dentro del mismo escenario/tenant. La UI del briefing sigue separada del motor. El provisionador de QA sólo ejecuta administración en el contenedor local y no amplía grants runtime/migrator. [ADR-008](decisions/ADR-008-own-analytics-and-versioned-assignments.md) registra estas decisiones.

## Dashboard de manager — Checkpoint 15

El dominio de `analytics` incorpora agregación pura de equipo, comparaciones y evidencia común sobre valores inmutables. Aplicación depende de `TeamAnalytics`, `AssignmentRepository` y `TeamReportReader`, sin imports SQL/FastAPI/SDK. Lectura, gestión de asignaciones e informe tienen casos de uso distintos, inyectados desde bootstrap. SRP separa agregación/autorización/persistencia/presentación; ISP separa los tres ports; DIP mantiene los adaptadores fuera de aplicación. Reutilizar la consulta y decodificación del 14 y la proyección del 13 preserva sus invariantes, sin duplicar scoring o crear un repositorio genérico.

La nueva capacidad de lectura se limita a SDRs activos de la misma empresa y roles OrganizationAdmin/SalesManager. Muestra global de 500, equipo/asignaciones paginados por separado en 20, búsqueda literal por nombre y totales calculados en SQL sin cargar transcripts. El detalle reutiliza `ParticipantAnalytics` bajo un contexto explícito de equipo. Las series y comparaciones conservan condiciones de evaluación; no se presenta el primer intento de una persona y el último de otra como progreso.

Un informe de equipo requiere un reader específico, SDR seleccionado y llamada cerrada sin coach pendiente. La proyección reutilizada comprueba el resultado y linaje efectivo; los endpoints de llamada/evaluación ordinarios conservan propiedad. Se revisa la política INSERT del job para que SELECT ampliado no conceda escritura. El frontend distingue modo propio/manager en ruta, consulta y acciones, sin solicitud automática de evaluación en manager.

Asignación idempotente, destino inmutable, auditoría y cancelación por columna. Advisory lock de empresa compartido con cambios de membresía, reautorización tras espera y bloqueo del escenario durante la creación. Migración Alembic `2f4721a2381f` añade políticas e índices, conservando 28 tablas y los privilegios worker. No se incorporan dependencias. [ADR-009](decisions/ADR-009-manager-analytics-and-readonly-reports.md) documenta decisiones y límites.

## Selección de candidatos — Checkpoint 16

`hiring` separa dominio inmutable, ciclo de vida en `HiringService`, informes en `HiringReports`, port `HiringRepository`, adaptador SQL y controlador HTTP. Dependencias apuntan hacia contratos y dominio; bootstrap compone los adaptadores. `AssessmentAccess` autoriza sólo la llamada asignada dentro del runner existente. La práctica ordinaria conserva sus permisos. No se duplican motor, scoring, jobs ni proyección de informes.

SRP separa invitación, autorización de informes y persistencia. ISP limita la extensión del runner al único método que necesita. DIP mantiene frameworks/SQL/SDK fuera de aplicación. OCP permite reutilizar llamadas e informes con autorización específica; contratos se verifican con integración real y dobles existentes. Modelos frozen y restricciones de versión/membresía preservan las invariantes. Las rutas frontend son diferidas; API y estado están separados y las consultas se identifican por usuario/empresa/batería, con `gcTime: 0` y ocultación de datos ante error de acceso.

Dos tablas privadas, aceptación transaccional, token persistido sólo como hash, versiones selladas, un intento/slot, Coach OFF y política de resultados aplicada en API/RLS. La revocación conserva evidencia del manager. Roster de veinte filas y comparación de hasta veinte baterías. [ADR-010](decisions/ADR-010-candidate-batteries-and-result-policy.md) explica los límites.

La lectura de simulaciones usa una función STABLE de PL/pgSQL con SECURITY INVOKER que conserva literalmente la expresión de empresa/propietario/slot/versión anterior. Evita expandir sus subconsultas repetidamente al planificar consultas de turnos/evaluaciones. RLS permanece activa dentro de la función, search_path está fijado y EXECUTE se concede sólo a runtime; no hay permisos de tabla adicionales.

## Generación asistida de escenarios — Checkpoint 17

`ScenarioGenerationWorkflow` depende del port específico `ScenarioGenerationPort` y de una fábrica de contextos transaccionales. Comprueba `scenario.manage`, libera SQL, genera con un límite global de 45 segundos y abre una transacción nueva. Antes de crear el borrador reautoriza, adquiere el bloqueo de organización compartido con cambios de miembros y reautoriza tras la espera. `ScenarioBuilder.create_generated` persiste escenario, borrador completo y auditoría en la misma transacción. Un error del proveedor o una revocación impide la creación.

El adaptador `LLMScenarioGenerator` compone un prompt separado sobre el `LLMPort` compartido y convierte la salida estructurada en `DraftChanges`. UUIDs, reglas, dificultad y políticas de revelación se construyen en el servidor. El dominio contiene la procedencia inmutable y las comprobaciones puras del perfil generado; SQLAlchemy/FastAPI/HTTPX quedan fuera del dominio y del caso de uso. SRP separa orquestación, compilación, calidad, persistencia y presentación; ISP añade un port pequeño y DIP permite fake o proveedor compatible mediante bootstrap. No se crea un repositorio genérico ni un segundo editor.

`generation` pertenece sólo al borrador privado. El repositorio conserva su valor al guardar y runtime no tiene UPDATE de esa columna. `ScenarioVersion` y su hash permanecen iguales. Publicar requiere confirmación explícita y repite las invariantes del perfil generado; no existe publicación desde el generador. El frontend carga la nueva ruta de forma diferida y distingue el estado por usuario/organización/escenario. Las notas se muestran en el editor, sin entrar en briefing, entrenamiento o mundo sellado. [ADR-011](decisions/ADR-011-ai-assisted-scenario-generation.md) documenta decisiones y alcance.

## Ciclo de PWA — Checkpoint 21

`shared/pwa` separa proveedor de infraestructura, contexto, política de rutas/adaptadores de navegador y vistas públicas. El registro vive en raíz; avisos y pantallas consumen sus acciones. Consentimiento de recarga por pestaña/URL con caducidad, sin auto reload externo y con bloqueo en ambas rutas de llamada. Arranque offline público y fallback por fallo real de red en inicialización de acceso; caída durante uso conserva el árbol en memoria. React Query no pausa mutaciones para reenviarlas al volver. Sin cambios de dominio/backend ni dependencias; [ADR-015](decisions/ADR-015-controlled-pwa-updates-and-public-offline-shell.md).

## Fronteras de seguridad — Checkpoint 22

Identidad verificada con caducidad UTC, comprobada antes de transacciones y al recibir/esperar frames. Middleware ASGI de tamaño/plazo/tipo JSON, decodificador compartido y `RateGuard` con contador sustituible Redis/memoria; composición elige Redis compartido en producción. Ventanas atómicas con TTL, claves sin tokens y rechazo cerrado ante indisponibilidad. No se confía en cabeceras reenviadas desde la aplicación. Errores y logs no reproducen input/trazas sensibles. Sin cambios del dominio de simulación ni de esquema; [ADR-016](decisions/ADR-016-transport-budgets-and-expiring-identities.md).

## Observabilidad y rendimiento — Checkpoint 23

Metadatos tipados/ports en shared; persistencia/proyecciones de observabilidad en su módulo y selección de adaptadores en bootstrap. Dominio de simulación/voz independiente de SQL, métricas y trackers. La evaluación devuelve un resultado operativo pequeño al worker para medir estado/espera sin exponer ni cambiar su resultado de negocio. API consulta historial por servicio autorizado y repositorio con predicado tenant/RLS.

ContextVar restaura correlación al salir; middleware HTTP/WS y eventos SQLAlchemy miden sólo metadatos. Cola asíncrona acotada y escritura separada: no se mantiene una transacción mientras responde el proveedor. El tracker no acepta excepciones/cuerpos privados. Contadores locales acotados, logs del worker separados y sin apariencia de agregado global. Tras medir, se agrupan `set_config` LOCAL parametrizados: perfil 16→6 consultas y lote de 12 valores 12→1, sin caché ni cambios especulativos de consultas de negocio. [ADR-017](decisions/ADR-017-private-telemetry-and-measured-query-budgets.md).
