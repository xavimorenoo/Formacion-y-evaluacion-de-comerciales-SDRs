# Seguridad y privacidad

Fecha: 2026-11-01. Estado: Checkpoints 0-20 validados manualmente; 21 cerrado en `febfc0b` tras verificación técnica y aprobación de Xavier. Checkpoint 22 cerrado en `7261a54` con aprobación de Xavier tras verificación técnica. Checkpoint 23 cerrado en `00ad1c3` con aprobación de Xavier tras verificación técnica propia del agente. Checkpoint 24 cerrado en 474acc4 con CI aprobada y validación técnica delegada por Xavier el 2026-10-31. Checkpoint 25 cerrado técnicamente el 2026-11-01 tras la validación manual delegada solicitada por Xavier. Desarrollo del roadmap 0–25 completado en su alcance; entrega 25 autorizada por Xavier el 2026-11-01 para commit/push a origin/main. CI de la entrega y preparación del lanzamiento son condiciones de publicación del servicio.


## Benchmarking propio — Checkpoint 20

Lectura con `simulation.read_own`, identidad y membresía vigentes, contexto RLS y predicados explícitos de tenant/participante. Incluso manager consulta sólo sus prácticas en estos endpoints; conserva por separado las capacidades de equipo del 15. Candidate no recibe este permiso. Sin nuevos grants, RLS, funciones privilegiadas o esquema.

La proyección devuelve puntuaciones, fechas, condiciones observadas y UUIDs autorizados; no devuelve transcript, hipótesis, snapshots, reglas o audio. La lectura de metadatos de voz sigue siendo propia; sólo se proyectan cobertura/modalidad y perfiles, sin ampliar lectura ajena. Informe añade UUID de versión como metadata opcional. Datos en memoria por usuario/organización/versión/página, HTTP `no-store`, sin caché privada PWA; error de acceso oculta datos anteriores. [ADR-014](decisions/ADR-014-version-specific-benchmark-progression.md).

## Compartición interna — Checkpoint 19

`learning.read` permite a miembros activos ordinarios leer copias publicadas de su organización. `learning.publish` corresponde a OrganizationAdmin/SalesManager; `learning.propose` añade Coach para proponer momentos. Candidate no recibe estas capacidades ni acceso por una URL. Compartir exige llamada finalizada propia ordinaria o de SDR activo del equipo; no admite llamadas de selección. La API reutiliza autorización/proyección existentes, sin ampliar RLS de simulaciones originales.

Dos tablas nuevas con RLS forzada, contexto de tenant y membresía/roles vigentes. Sin grants públicos ni de worker. FK y triggers validan turno/rama, cita SDR exacta, ruta efectiva, contexto y revisión. Publicación y retirada dejan auditoría. El payload es inmutable para runtime; retirar no permite reutilizar el ID. Coach sólo consulta sus propuestas o momentos publicados; managers moderan con revisión esperada. Listados de momentos requieren replay activo.

El replay no contiene audio, metadatos privados de voz, prompts ni snapshots del motor. Sí duplica transcript, anotaciones y evaluación disponible: retención/borrado debe cubrir también estas copias y sus momentos. Retirar no borra físicamente y la baja del participante original no retira la publicación; un manager debe hacerlo explícitamente. Cada petición del espectador exige membresía vigente. Una vista abierta refresca acceso cada diez segundos y al recuperar foco, ocultando datos ante denegación; no puede deshacer lo ya leído o copiado. Consultas privadas en memoria y HTTP `no-store`, sin caché privada PWA. El retorno tras login admite sólo rutas internas de replay, conserva el destino en el router y no concede permisos ni persiste tokens. [ADR-013](decisions/ADR-013-internal-replays-and-editorial-moments.md).

## Voz — Checkpoint 18

WebSocket exige Origin permitido, identidad verificada en el primer mensaje y acceso vigente al intento propio antes de recibir audio. Se comprueban revisión/rama/estado y ámbito exacto del candidato. JWT no va en URL. Tamaño por trama/total, duración, tiempo de recepción y capturas están acotados; tipos y cabeceras de contenedor se validan. STT/TTS tienen timeout y concurrencia acotados, sin redirecciones ni reintentos automáticos.

La voz real requiere activación explícita y permiso del navegador; UI identifica el envío al proveedor STT configurado. Pein mantiene audio sólo en memoria para esa operación y conserva texto/metadatos privados. TTS recibe únicamente texto del turno confirmado. Tras esperar se reautoriza antes de persistir/devolver. Revocación o cambio de rama no autoriza escritura tardía. Desconexión cancela trabajo local; no garantiza cancelación remota.

La tabla de metadatos tiene RLS forzada y acceso de participante exacto, FK compuestas e invariantes de vínculo. Runtime sólo puede actualizar `command_id`; sin DELETE ni grants de worker, anon, authenticated o service_role. Manager no obtiene audio/metadata de otra persona por su rol. Las claves de proveedores quedan en backend, sin respuestas privadas en logs, caché PWA o `VITE_*`. HTTP privado usa `no-store`; al salir se liberan tracks, sockets y URLs de audio.

Pruebas negativas cubren mensajes binarios de autenticación, Origin/JWT inválidos, tamaños, llamada/turno ajenos, candidato y revocación durante STT. Añadir retención de audio requeriría consentimiento, Storage privado, caducidad y borrado conjunto; no se implementa en este MVP. [ADR-012](decisions/ADR-012-provider-agnostic-voice.md).

## 1. Fronteras de confianza

El navegador, las entradas del SDR, los borradores de clientes, los documentos futuros y los resultados LLM son datos no confiables. FastAPI verifica identidad, alcance y permisos antes de ejecutar un caso de uso. Un UUID difícil de adivinar no es una autorización.

El esquema de negocio `pein` está fuera de Data API y sin acceso para los roles públicos `anon`, `authenticated` y `service_role`. No se exponen tablas de negocio al navegador. Esta separación usa los controles de esquema y privilegios descritos en la [guía de seguridad de Data API](https://supabase.com/docs/guides/api/securing-your-api).

RLS en las tablas privadas de identidad, tenant, auditoría, escenarios, simulaciones, evaluaciones, selección, voz y aprendizaje refuerza la defensa, con `USING` y `WITH CHECK` apropiados. Desde el Checkpoint 19 hay 33 tablas en el esquema: 30 de datos con RLS activada y forzada, y tres catálogos RBAC estáticos (`roles`, `permissions`, `role_permissions`) sin escrituras para runtime. El 22 corrige el conteo documental previo; no modifica las políticas. El rol runtime no es dueño de tablas, superusuario ni tiene `BYPASSRLS`; migraciones usa otro rol. No se asume que una política protege consultas ejecutadas como administrador. Véase [RLS de Supabase](https://supabase.com/docs/guides/database/postgres/row-level-security).

## 2. Identidad y contexto de organización

Supabase Auth autentica; Pein autoriza. FastAPI comprueba firma, algoritmo permitido (`HS256`, `RS256` o `ES256`), issuer configurado, audience, caducidad, fecha de emisión, sujeto y `session_id`. Para claves asimétricas usa JWKS con caché de cinco minutos y una recarga acotada si rota el `kid`; para la firma simétrica local contrasta además el bearer con `/auth/v1/user`. Solo admite cuentas confirmadas y no anónimas. La implementación sigue la [documentación JWT de Supabase](https://supabase.com/docs/guides/auth/jwts).

`user_metadata`, `app_metadata` y cualquier claim de rol no son fuente de permisos de Pein. Membresías, concesiones y sesión vigente se leen en PostgreSQL en cada petición; incluso claims firmados pueden quedar desactualizados después de una revocación. La documentación de [RLS y claims](https://supabase.com/docs/guides/database/postgres/row-level-security#authjwt) distingue los metadatos editables por el usuario.

Secuencia implementada por transacción:

1. Verificar identidad y estado del usuario. Establecer contexto local de usuario con el ID interno resuelto por identity.
2. Consultar solo sus membresías para seleccionar organización; esta consulta tiene una política propia y no necesita inventar un tenant antes de seleccionarlo.
3. Verificar membresía activa y permiso para operación/recurso. Construir `OrganizationContext` en backend.
4. Establecer `app.organization_id` como parámetro local a la transacción y ejecutar repositorios con ese contexto explícito. Sin contexto, las tablas tenant deniegan acceso.
5. Finalizar transacción y liberar conexión sin conservar contexto para otro usuario del pool.

El contexto SQL es defensa frente a errores de consultas, no una credencial que pueda suministrar el navegador. La API lo establece después de verificar la operación. Las políticas de identidad/membresías evitan recursión y las consultas de miembros proyectan solo los campos autorizados. La transacción termina antes de liberar la conexión; las variables locales no sobreviven al pool.

Toda nueva petición, comando de negocio WebSocket y reconexión revalida permisos. Si una membresía es revocada durante una llamada, no se aceptan más turnos ni se entregan nuevos datos privados. Los jobs llevan `organization_id` y referencia de recurso, nunca un contexto global reutilizable. Al ejecutarse se comprueba vigencia del recurso, organización y autorización del trabajo; jobs internos de cierre/retención usan una identidad técnica de alcance explícito y auditado.

## 3. Matriz inicial de permisos

Los permisos implementados son códigos de capacidad resueltos por una política de aplicación, sin comparaciones repetidas de roles dentro de endpoints. Además de organización, miembros, auditoría y soporte, existen `scenario.read`, `scenario.manage` y `scenario.publish`. El catálogo entrega una proyección mínima con título, estado y última versión a quienes pueden leer; borrador, detalle privado, edición, archivo y restauración exigen `scenario.manage`, y publicar exige además `scenario.publish`. «Equipo» abarca la organización, sin jerarquías de subequipos.

| Capacidad | OrganizationAdmin | SalesManager | Coach | SDR | Candidate |
| --- | --- | --- | --- | --- | --- |
| Configurar organización y membresías | Sí | No | No | No | No |
| Crear/editar/publicar escenarios | Sí | Sí | No | No | No |
| Ver contenido sellado del builder | Sí | Sí | No | No | No |
| Consultar replays/momentos publicados internos | Sí | Sí | Sí | Sí | No |
| Ejecutar práctica propia | Sí | Sí | Sí | Sí | Solo asignaciones vigentes |
| Ver informe propio | Sí | Sí | Sí | Sí | Según política de selección |
| Ver informes finalizados de SDR activos del equipo | Sí | Sí | No; sólo copias compartidas | No; sólo copias compartidas | No |
| Publicar/retirar replay y confirmar momentos | Sí | Sí | No | No | No |
| Proponer un momento sobre un replay | Sí, publicación directa | Sí, publicación directa | Sí, requiere confirmación | No | No |
| Asignar formación | Sí | Sí | No | No | No |
| Invitar/comparar candidatos | Sí | Sí | No | No | No |
| Confirmar/compartir momentos | Sí | Sí | Propuesta, sin publicación | No | No |
| Acceder a secretos o credenciales | No desde UI | No | No | No | No |

Coach puede analizar llamadas del personal, no los datos de candidatos por ser simplemente miembro de la organización. El participant view oculta estado/facts durante la llamada incluso si quien practica tiene rol manager. Obtener soluciones del builder antes de practicar es posible para sus autores; esos intentos se identifican como práctica de autor y no se presentan como evaluación ciega.

SuperAdmin es un rol global de plataforma. Su operación sobre una organización concreta requiere selección explícita, permiso de soporte y auditoría; no se habilita acceso automático indiscriminado a transcripciones. OrganizationAdmin no puede conceder SuperAdmin.

Candidate y roles de personal se excluyen dentro de una misma organización. Si la persona se incorpora al equipo, un caso de uso explícito cambia la membresía y sus permisos. Una invitación se guarda como hash, caduca y se consume de forma atómica; 2-3 asignaciones no conceden permisos de listado del equipo.

## 4. Datos de una simulación

Durante la llamada solo se devuelven brief público, hipótesis propia del participante, mensajes confirmados, tiempo visible, estado de conexión y controles permitidos. Snapshots, grafo, rúbrica interna, hechos ocultos, confianza/interés y point of no return no viajan al cliente. Una respuesta de coach debe explicar el comportamiento del SDR sin revelar la solución del escenario.

El post-call puede revelar hechos y timeline a participantes autorizados cuando el intento ha terminado. Selección puede retener soluciones/informe para no contaminar el resto de pruebas; la política se fija con la invitación. El backend aplica la política también a endpoints alternativos, descarga de replay y futuras comparticiones.

No permitir al agente LLM invocar repositorios o herramientas administrativas. Separar instrucciones de sistema, escenario y texto del usuario; validar salida estructurada, referencias y acciones. La barrera factual propuesta está en [AI_ARCHITECTURE](AI_ARCHITECTURE.md).

## 5. Sesión frontend, transporte y PWA

La sesión y los tokens Auth se mantienen en memoria, sin persistencia en localStorage, IndexedDB ni caché. Recargar o cerrar la app exige volver a autenticarse. Si se necesita persistencia entre aperturas, se revisará una sesión mediada por backend con cookie HttpOnly como cambio de arquitectura explícito.

REST autenticado usa bearer en header. CORS explícito, tamaños máximos, validación estricta y HTTPS/WSS en producción. El WebSocket actual exige Origin permitido, recibe el bearer en su primer mensaje dentro de diez segundos y no coloca JWT en URL. Antes de entregar datos autentica el token; cada turno y recuperación vuelve a comprobar en PostgreSQL la sesión, el usuario, la membresía y el permiso. El 22 aplica además caducidad del JWT durante la conexión y antes de transacciones. ADR-016 revisa la alternativa de ticket de un uso y conserva el bearer de primer frame. Hay cuotas compartidas de aperturas/mensajes por peer y transacciones por sujeto; no equivalen a un límite de sockets simultáneos, que debe dimensionarse en el proxy antes de producción.

Respuestas privadas con `Cache-Control: no-store`; TanStack Query sin persistencia privada y con claves usuario/tenant. Limpiar datos en memoria, conexiones y URLs temporales al cambiar organización o cerrar sesión. El service worker implementado precachea los recursos estáticos producidos por Vite y el shell de navegación; `/api` está excluida del fallback y no hay reglas de caché runtime. Por tanto, no cachea respuestas de Auth, Storage privado, perfiles, organizaciones, informes, audio ni futuros WebSockets.

La PWA muestra un estado offline honesto: la estructura puede estar disponible, pero los datos de cuenta y organización requieren red. No almacena turnos para enviarlos después y ofrece una actualización pendiente mediante acción del usuario. El 21 ya protege ambas rutas de llamada ante actualizaciones. React escapa el texto; la CSP del frontend debe configurarse en el hosting productivo con los destinos concretos de Auth, sin declararla implementada por esta API. Si se introducen cookies autenticantes, añadir protección CSRF para operaciones modificadoras; no confiar solo en CORS.

## 6. Storage, secretos y minimización

Storage usa buckets privados y `StoragePort`; claves opacas vinculadas a metadatos tenant. El prefijo de la ruta no sustituye autorización. El backend verifica acceso antes de emitir una URL temporal, y usa expiración corta. Audio no se almacena por defecto. Su futura captura persistente requiere una opción explícita y registro de consentimiento según la política adoptada.

`.env.example` documenta únicamente configuración compartible; `.env`, `infra/.env.local` y `.cache/demo-accounts.json` quedan ignorados. Variables públicas y la configuración Auth entregada al navegador nunca contienen claves secretas, credenciales de base de datos ni service role. El backend rechaza una clave `sb_secret` o JWT de `service_role` configurada como clave publicable.

Desde el 9, `PEIN_LLM_API_KEY` se almacena como `SecretStr` de configuración privada y solo se usa en el header del transporte backend. La base URL debe ser HTTPS o HTTP de loopback; rechaza usuario/contraseña, query y fragmento. No se siguen redirecciones ni proxies de entorno. El usuario no puede elegir el endpoint mediante la API. Antes de enviar conversación privada se ejecuta un probe sintético; una incompatibilidad no activa un modo permisivo. Los logs registran metadatos y medidas, nunca claves, prompts, transcript o cuerpo de errores del proveedor.

Retención configurable por organización para transcript, audio, informes y derivados; diseño de exportación y eliminación conjunta desde el inicio. La inmutabilidad de auditoría funcional no significa conservar datos personales para siempre. [DATABASE](DATABASE.md) identifica copias y referencias que deberá resolver una eliminación.

Este documento recoge decisiones técnicas orientadas a privacidad. Políticas concretas de retención, información a candidatos, consentimiento y acuerdos con proveedores se cerrarán antes de producción; no se afirma cumplimiento legal por tener estos documentos.

## 7. Verificación incremental

Verificado en el Checkpoint 3: A no lee ni modifica B cambiando ID, header o cuerpo; una membresía revocada deja de autorizar; metadatos editables no elevan roles; Candidate no obtiene listado de personal ni se combina con roles de plantilla. Conexiones SQL sin contexto fallan; reutilización del pool entre tenants no hereda contexto. También se cubren firma JWT falsificada, rotación JWKS, logout, último administrador, carreras de desactivación y soporte global auditado.

Verificado en el Checkpoint 4: el manifiesto, sus iconos normal y maskable, el registro del service worker y los criterios de instalación atribuibles a la aplicación. El build solo precachea catorce recursos estáticos; no incorpora respuestas privadas. La suite comprueba navegación protegida y ausencia de desbordamiento horizontal en escritorio y Pixel 7.

Verificado en el Checkpoint 5: RLS forzada niega lectura sin permiso y entre organizaciones; FK compuestas rechazan referencias cruzadas; el rol runtime solo puede ensamblar versiones con `scenario.publish`; una transacción no puede confirmar una versión abierta o sin un fact puntuable; triggers impiden añadir, editar o borrar contenido sellado. `anon`, `authenticated` y `service_role` no reciben privilegios sobre las seis tablas nuevas, y el esquema privado continúa fuera de Data API.

Verificado en el Checkpoint 6: `scenario_drafts` tiene RLS activada y forzada; `anon`, `authenticated` y `service_role` no reciben privilegios. La matriz de API confirma que OrganizationAdmin y SalesManager administran y publican, Coach y SDR solo reciben el catálogo mínimo y Candidate no accede. El control de revisión rechaza sobrescrituras obsoletas, el archivo bloquea cambios y el preview del navegador no incluye facts, dependencias ni objeciones privadas. Las pruebas E2E recorren creación, edición, publicación y archivo en escritorio y móvil.

Verificado en el Checkpoint 7: las siete tablas de simulación tienen RLS activada y forzada, privilegios mínimos y ninguna concesión a `anon`, `authenticated` o `service_role`. Una llamada solo es visible para su membresía participante, incluso ante otro SDR de la misma organización; Candidate carece de las capacidades de práctica/replay. Las FK compuestas, checks y trigger diferido impiden mezclar tenant, versión, rama o procedencia. El agente fake recibe únicamente facts autorizados y el motor rechaza una revelación bloqueada antes de persistirla.

Verificado en el Checkpoint 8: el catálogo y el briefing excluyen persona, facts y objeciones privados; la sesión REST/WS proyecta solo información pública y transcript propio. El handshake comprueba Origin y exige autenticación previa al primer payload; cada comando usa una transacción propia y el ID/revisión impiden duplicar cambios. La recuperación y el vencimiento dependen del reloj del servidor. Faltan pruebas negativas exhaustivas de Origin, límites de conexión y ticket de un solo uso; se registran para el Checkpoint 22.

Verificado en el Checkpoint 9: la reserva tiene RLS forzada y FK compuesta; otra organización no puede leerla aun falsificando el contexto de membresía. No hay transacción abierta durante generación. Revocar Auth mientras el proveedor espera impide confirmar su respuesta y deja solo una reserva con caducidad. Las pruebas unitarias rechazan hechos fuera de contexto, variantes inexistentes, texto libre, actos de reunión no solicitada, JSON inválido y respuestas incompletas; comprueban minimización del contexto y ausencia de secretos en logs. Un fallo conserva revisión y transcript. Estas pruebas no sustituyen la auditoría exhaustiva de inyección ni certifican un modelo concreto; el smoke real no se ha ejecutado.

Checkpoint 18: audio transitorio sin retención. Checkpoint 19: compartición interna revocable. Caché PWA avanzada en el 21. Conservar audio en el futuro exigiría consentimiento, Storage privado y política de borrado específica. Checkpoint 22: auditoría dedicada IDOR, JWT, controles de acceso, prompt injection, XSS, CSRF cuando aplique, límites, CORS y subidas. Esa auditoría no aplaza los controles de seguridad básicos de fases anteriores.

Verificado en el Checkpoint 10: esquema semántico estricto, citas exactas con offsets Unicode, claves limitadas a temas candidatos y objeciones activas, actor/tiempo asignados por servidor y evidencia rechazada ante baja confianza o conflicto. El contexto no envía descripciones ocultas de facts, condiciones, pesos ni respuestas permitidas de objeción. Los tags entre corchetes no controlan la llamada. Un patrón conocido de metainstrucciones omite análisis semántico y no produce cambios por sus hallazgos; quotes, negaciones y referencias históricas tienen casos negativos. Estos controles reducen errores, pero no garantizan detectar toda inyección ni corregir un juicio semántico equivocado que cite texto real.

La evidencia conserva las políticas privadas de `simulation_events`; el payload REST/WS no la publica. Los tests reales verifican citas sobre turnos persistidos, atomicidad, ausencia de transacción durante análisis y respuesta, y fallo de análisis sin generar prospecto ni modificar revisión/transcript. El pain de catálogo, eco del SDR, hecho público y ruido no cualifican una reunión. La suite sigue forzando fake; no se ha evaluado un modelo real ni completado la auditoría dedicada del 22.

Verificado en el Checkpoint 11: una intervención y sus comandos tienen RLS forzada y pertenencia a la llamada propia. Otro SDR, Candidate y otra organización no pueden actuar sobre ella. La API estricta no acepta un snapshot elegido por el cliente; solo recupera el snapshot de la intervención pendiente bajo autorización y bloqueo. FK compuestas refuerzan turno/rama/snapshot; el guard de linaje rechaza un padre activo o posiciones incompatibles. Dos comandos de rewind idénticos concurrentes crean una sola hija; contenido distinto o revisión obsoleta recibe conflicto. Una reserva activa del proveedor bloquea acciones del coach.

Explicación/recomendación son texto controlado y la cita propia se escapa con React. El payload público omite estado, facts internos y snapshots. Contextos de IA y transcript vigente excluyen los sufijos descartados, conservados en el replay privado. El runtime no puede editar explicaciones, citas, linaje ni recibos, y no puede borrar intervenciones/comandos. La limpieza de pruebas usa el rol local privilegiado y elimina únicamente sus cuentas/organizaciones; no constituye una operación administrativa publicada ni una política de retención.

## Evaluación y worker — Checkpoint 12

POST/GET de evaluación reautorizan `simulation.read_own` y consultan la llamada bajo el contexto tenant/membresía de las políticas existentes. Candidate, otro SDR y otra organización no acceden al trabajo o resultado. POST exige ENDED y coach resuelto; el guard SQL comprueba destino final, misma versión/rama/revisión. Runtime solo solicita/lee; no puede alterar score, estado o resultado.

`pein_worker` usa credencial separada, sin BYPASSRLS, Auth, modificación de simulación/escenario ni DELETE. Lee metadatos globales de jobs mediante privilegios de columnas; `result` no es legible globalmente. RLS de fuentes exige job RUNNING, token coincidente y lease vigente en contexto de transacción. Token caducado/ajeno no da acceso. Resultados terminales y destino son inmutables; propietario tardío no confirma. Los GUC de contexto solo los establece el servidor confiable, nunca el cliente.

Mensajes Redis contienen solo UUID, sin transcript, tokens o credenciales. Errores públicos son códigos controlados, sin texto de proveedor ni traceback. Citas exactas y referencias a turno se validan contra el linaje efectivo; crítica sobre una rama descartada no se acepta. La existencia de una cita no garantiza corrección de la interpretación semántica. El prompt trata el transcript como datos y excluye hechos no revelados; no ofrece herramientas de acceso a SQL. El fake se identifica explícitamente y no inventa evaluación positiva.

Resultados JSON locales del comando de demo son privados y se guardan en `.cache`, fuera de Git. No se cambia el caching de PWA ni se publica un informe durante la llamada. Revisión de retención, borrado administrativo, límites globales y endurecimiento de producción siguen en sus checkpoints.

## Informe post-call — Checkpoint 13

GET de `/v1/organizations/{organization_id}/simulations/{simulation_id}/report` reautoriza `simulation.read_own` y usa RLS del participante. Candidate no tiene ese permiso; otros SDR, Coach, SalesManager y OrganizationAdmin tampoco acceden a una llamada ajena en esta fase. END y ausencia de coach pendiente son requisitos, antes de leer la versión sellada o devolver el informe. Las vistas de equipo/candidato se incorporarán con su política en sus fases.

El DTO expone los estados interés/confianza y oportunidades únicamente después del cierre autorizado. Omite snapshots, hashes de estado, reglas de desbloqueo, persona completa, leases y detalles internos de análisis. Rechaza resultados de otra simulación/rama/revisión/contenido sellado. Las citas del análisis deben coincidir exactamente con el turno, y nunca se representa texto mediante HTML sin escapar.

Respuestas `no-store`, recursos privados fuera del caché PWA y consultas en memoria con usuario/organización/simulación. La consulta se elimina al desmontarse y Auth limpia el caché al cambiar de usuario. Los errores de reautorización ocultan datos antiguos. No hay enlaces públicos, exportación de informes ni almacenamiento del transcript en localStorage.

## Analítica propia — Checkpoint 14

GET `/v1/organizations/{organization_id}/analytics/me` requiere `simulation.read_own` y membresía activa. No acepta user/member ID ni agrega equipo. Predicados SQL de organización/membresía refuerzan RLS de simulaciones y evaluaciones; filtros nunca conceden acceso. Opciones de escenario proceden únicamente de intentos propios. Candidate recibe 403; otro SDR/manager/admin sólo ve sus intentos. Revocación posterior se comprueba de nuevo en cada petición. DTO omite hipótesis, transcript, persona, hechos ocultos, metadatos de job y hashes internos.

`scenario_assignments` en esquema privado `pein`, RLS ENABLE + FORCE, sólo SELECT runtime y política de organización/membresía propia. Se revocan privilegios PUBLIC/anon/authenticated/service_role. No hay vista privilegiada, SECURITY DEFINER ni grants nuevos al worker/migrator. [Guía RLS de Supabase](https://supabase.com/docs/guides/database/postgres/row-level-security) consultada para grants/políticas; las pruebas reales verifican allow/deny y permisos de tabla. Alembic sigue siendo la fuente de migraciones del proyecto.

El provisionador `app.bootstrap.assign_local` es administración local para QA: valida UUID, empresa, membresías activas, manager/admin asignador y versión sellada. Reutiliza el contenedor nombrado de Pein y no obtiene credenciales de un proyecto alojado. No es un endpoint público. Las pruebas limpian únicamente sus organizaciones/cuentas y ahora eliminan asignaciones antes de versiones/membresías.

Respuestas y cliente `no-store`, query keys por usuario/organización/filtros, gcTime cero y error de reautorización que oculta datos/opciones almacenados en memoria. React escapa títulos/citas. Intervalo/orden/paginación parametrizados, sin SQL proporcionado por clientes. Límite 500 de agregación, 20 por página y 366 días de intervalo. Dispositivos, caché offline y endurecimiento global se validarán en sus checkpoints de producción.

## Analítica e informes de equipo — Checkpoint 15

`analytics.read_team` y `assignments.manage` sólo corresponden a OrganizationAdmin/SalesManager. Aplicación autoriza membresía activa por petición. Políticas RLS invoker comprueban empresa/rol manager actuales y SDR destinatario activo, además del contexto establecido por el servidor. Filtros no conceden acceso. El esquema privado no se expone en Data API; no hay grants públicos ni nuevas concesiones al worker.

La analítica de equipo puede leer metadatos/resultados de llamadas SDR para agregación. Transcript/eventos/coach/snapshots sólo se leen con contexto de informe del SDR seleccionado y llamada ENDED sin intervención pendiente; el DTO conserva las exclusiones del 13. Una llamada activa, otro destinatario, candidato, empresa ajena o miembro revocado no entrega informe. No se amplían los endpoints ordinarios de práctica, WebSocket, report o job. `evaluation_own_insert` ahora exige expresamente la membresía propietaria; SELECT de equipo no permite crear jobs ajenos. Las escrituras de hijos del motor/coach ya exigían propietario y lo conservan.

Asignaciones: INSERT restringido por manager/tenant/SDR/assigned_by actual, UPDATE sólo sobre `cancelled_at` y política que exige cancelación; sin DELETE o edición de destino/plazo. API comprueba versión sellada y escenario activo, bloquea escenario durante creación y coordina cambios de miembros con advisory lock + reautorización. Unicidad parcial evita duplicados activos; auditoría sólo si cambia el estado. Las FK/trigger del 14 mantienen tenant y sellado.

Las consultas en memoria incluyen usuario/empresa/participante y filtros; error de autorización oculta datos, opciones y formulario. Informe manager no solicita evaluaciones ni enlaza controles ajenos. `no-store`, sin caché privada PWA/localStorage, citas/títulos escapados por React y búsqueda de nombre SQL parametrizada con comodines literales. [RLS oficial de Supabase](https://supabase.com/docs/guides/database/postgres/row-level-security) contrastada para SELECT y USING/WITH CHECK de cancelación. Las pruebas reales complementan estos controles; la auditoría exhaustiva sigue en el 22.

## Hiring — Checkpoint 16

La aceptación se liga al correo verificado del JWT y al usuario actual, no a metadatos editables ni a un user_id del cliente. Token de 256 bits, hash SHA-256 persistido, un consumo y caducidad máxima de treinta días. El enlace usa fragmento retirado inmediatamente de la URL; no aparece en query strings, auditoría o roster. Auth, token y datos privados permanecen en memoria. La PWA no cachea estas respuestas; siguen `Cache-Control: no-store`.

Candidate conserva sólo `organization.read` general. Acceso a llamadas mediante asignación exacta empresa/slot/versión/membresía, active Candidate sin otros roles, invitación vigente y Coach OFF. El rol no recibe equipo, catálogos, analítica propia, coaching ni evaluación ordinaria. Manager necesita permiso y rol actual activo OrganizationAdmin/SalesManager. Las comparaciones no aceptan baterías de otra empresa. Informes de candidato reservados por defecto; compartir exige terminar todas las llamadas y se verifica también en SELECT de evaluación. `evaluation_own_read` exige propietario y rol ordinario actual activo: Candidate no puede usar esa política alternativa para obtener resultados reservados.

`candidate_assessments` y `candidate_slots` usan RLS forzada y FKs compuestas. Runtime no puede borrar ni cambiar correo/hash/versiones/destinatario; sólo actualiza columnas mínimas y sus políticas/guards validan consumo, revocación permanente y vínculo único. La creación de una membresía Candidate requiere una invitación disponible con correo coincidente mediante trigger security-invoker. Sin SECURITY DEFINER, sin nuevos grants públicos o worker. Contextos de invitación y alcance se reinician al resolver cada sesión.

Pruebas reales cubren correo equivocado, aceptación/inicio concurrentes, tenant ajeno, endpoints privados, expiración antes/después de aceptar, revocación y política de resultados. La prueba directa con pein_runtime confirma que falsificar el flag manager no concede resultados, el candidato no lee/modifica la llamada del equipo y no tiene DELETE de sus slots. RLS complementa la autorización de aplicación, como describe la [documentación oficial de Supabase](https://supabase.com/docs/guides/database/postgres/row-level-security).

## Generación de escenarios — Checkpoint 17

Sólo `scenario.manage` permite generar y leer la propuesta privada. Se comprueba antes del proveedor y, con un contexto SQL nuevo, después; bloqueo de organización y reautorización tras la espera coordinan revocación y creación. Candidate, Coach, SDR, usuarios sin token y otras empresas no alcanzan el proveedor. La auditoría `scenario.generated_draft_created` se guarda junto al borrador. Un error no expone salida del modelo y no persiste contenido parcial.

Entrada de 20-3000 caracteres y dificultad predefinida, sin IDs, reglas de publicación o claves adicionales suministradas por el cliente. El modelo tiene un esquema estricto y su salida se transforma/valida en servidor. No hay herramientas, navegación, ejecución de código ni lectura de catálogos por el generador. La descripción se transmite al proveedor configurado y debe contener sólo información autorizada. Se mantienen logs operativos sin prompt/cuerpo/respuesta privados. Las notas y textos se renderizan escapados por React.

La columna JSONB nullable `scenario_drafts.generation` reutiliza RLS y grants privados existentes; no añade tablas, políticas públicas o acceso worker. Runtime puede insertarla, pero carece de UPDATE de esa columna; guardar elimina ese campo del UPDATE y el DTO editable no lo admite. Una llamada/publicación normal no recibe metadatos o notas. Los borradores manuales utilizan NULL de SQL, no null de JSON. Publicar un generado exige `reviewed_generation=true`, revisión esperada y validación de servidor; la UI desmarca la revisión con cualquier edición. Generar y guardar no ejecutan publicación.

HTTP mantiene `no-store`; consultas identificadas por usuario/empresa y sin persistencia privada. Las pruebas incluyen salida maliciosa/inestructurada, timeouts, revocación durante generación, roles y tenant incorrectos, procedencia no editable y denegación de publicación sin revisión. El análisis estructural no sustituye una revisión semántica y la detección de copia literal no detecta todas las paráfrasis privadas. Se conserva la auditoría exhaustiva del 22 y la verificación de proveedor real como trabajo separado.

## Almacenamiento PWA — Checkpoint 21

Precache `pein-public` limitado a recursos estáticos públicos del build; sin runtime caching, Background Sync, tokens persistidos ni consultas/mutaciones persistidas. El fallback excluye familias API/Auth/Storage, incluso sus raíces. La instalación no cambia permisos ni retención de negocio. Sesión y estado ya mostrado sólo en memoria; una recarga requiere login. Pruebas de producción inspeccionan Cache Storage/localStorage/sessionStorage tras autenticación y rechazan fallback HTML para API offline. HTTP/CDN y retención de assets anteriores deben respetar [PWA](PWA.md) en el hosting real; esto no sustituye la auditoría del 22.

## Auditoría y límites — Checkpoint 22

[SECURITY_AUDIT](SECURITY_AUDIT.md) registra hallazgos, correcciones, matriz por superficie, comandos y límites. Cuerpo HTTP 1 MiB/10 s, texto WS 32 KiB, JSON sin duplicados/no finitos y audio con las restricciones existentes. Redis comparte cuotas atómicas por dirección/sujeto; la memoria sólo se usa fuera de producción. 429 con Retry-After, 503 ante caída del control y health/readiness observables. Valores configurables en `.env.example`.

VerifiedIdentity conserva vencimiento UTC, también aplicado con la conexión pausada o tras esperar un frame. Los errores omiten input sensible y trazas; API con no-store/nosniff/no-referrer. Se mantienen RLS, permisos y no persistencia privada. PyJWT 2.15.1 y parches transitivos npm corrigen los avisos consultados; escáner local con excepción exacta para un marcador ficticio probado. El despliegue debe resolver TLS/CSP, red, proxies, concurrencia y presupuesto real; no se presenta el stack Docker de desarrollo como producción.

## Privacidad operativa — Checkpoint 23

`ai_runs` tiene organización obligatoria y RLS forzada. Roles de navegador no acceden; `audit.read` actual limita la consulta al admin de su tenant, y `platform.support` actual protege el snapshot general del proceso. Worker sólo inserta metadatos de su job, sin lectura/actualización/eliminación de historial. La poda separada exige organización, fecha antigua y `--apply` para eliminar hasta 1000 eventos; runtime/worker no reciben DELETE.

Logs sólo con ruta parametrizada, correlación y medidas; SQL se representa por hash, sin parámetros. Ni el buffer ni `ai_runs` conservan prompt, respuesta, audio o JWT. Exportadores fallidos no invalidan la respuesta del proveedor; pérdidas contabilizadas. El tracker recibe códigos fijos y no excepciones/trazas. La agrupación de contexto conserva `SET LOCAL` y se prueba entre transacciones y tenants. [Observabilidad](OBSERVABILITY.md).

Los advisors locales del 23 devuelven cero ERROR y 171 WARN (initplans RLS, políticas permisivas y search_path de cinco funciones previas). Las últimas son invoker y el catálogo confirma que los roles no privilegiados no pueden crear objetos en `pein`/`public` ni omitir RLS. Se registra su endurecimiento y la revisión de planes/carga antes de producción en el [roadmap](ROADMAP.md); no equivale a ausencia de recomendaciones de seguridad/rendimiento.

El 25 fija el search_path de esas cinco funciones y verifica sus triggers: 0 ERROR / 166 WARN, con recomendaciones RLS de rendimiento pendientes de carga representativa. Actualiza Vite/Zod/Vitest, transitivos compatibles y certifi; auditorías finales de dependencias npm de producción y Python sin avisos conocidos. Quedan 23 avisos npm bajos/moderados de desarrollo, sin forzar cambios incompatibles para silenciarlos. [PRODUCTION_READINESS](PRODUCTION_READINESS.md) registra fuentes, alcance, rollback histórico no soportado y requisitos externos antes del lanzamiento.
