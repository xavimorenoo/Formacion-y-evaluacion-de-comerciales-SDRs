# ADR-013 — Replays internos y momentos editoriales

Fecha: 2026-10-16. Estado: implementado en el Checkpoint 19, validado manualmente y aprobado por Xavier el 2026-10-16. El 18 fue aprobado por Xavier y cerrado en `337fbab`. Sus mejoras adicionales de voz e IA se reservan para versiones posteriores.

## Contexto

Pein ya dispone de informe propio, informes de SDR para managers y resultados de selección con política específica. Compartir una conversación con el equipo no debe abrir las llamadas originales ni las pruebas de candidatos. Un momento debe apuntar a un turno confirmado de la ruta efectiva, incluyendo turnos heredados de ramas anteriores y excluyendo los descartados por rewind.

## Decisión

Se incorpora el módulo `learning` con dominio/read models, ports, casos de uso, repositorios SQL y API. Se reutilizan la autorización y proyección de `PostCallReports`, el acceso propio y el lector de informes de equipo existentes. La publicación es explícita, para OrganizationAdmin/SalesManager, sobre una llamada propia ordinaria o de un SDR activo del equipo. Exige llamada finalizada y coaching resuelto. Candidate y llamadas de selección quedan excluidos.

Un replay es una instantánea privada del informe al publicarlo: transcript anotado, timeline, estados, intervenciones y evaluación completada disponible en ese momento. Se omiten evaluación pendiente/fallida y metadatos de voz. La instantánea no incluye audio, prompts, snapshots internos ni reglas del escenario. La UI explica qué se comparte y exige confirmar revisión. El nombre del participante y las dimensiones de contexto se conservan como eran al publicar.

La copia evita modificar RLS de simulaciones, versiones, eventos o evaluaciones. Un espectador no obtiene acceso al endpoint original, a WebSocket de práctica, al motor ni a resultados no compartidos. La copia no se actualiza cuando termina una evaluación posterior. Para incluir contenido posterior, un manager retira la publicación y comparte otra copia con un ID nuevo. Una URL retirada nunca se reactiva. No es un enlace público ni un token que otorgue acceso: exige login y membresía ordinaria vigente de la misma organización.

La biblioteca ofrece replays compartidos y momentos publicados a miembros OrganizationAdmin/SalesManager/Coach/SDR. Nuevas capacidades `learning.read`, `learning.publish` y `learning.propose`; Candidate no recibe ninguna. Managers publican/retiran y confirman propuestas. Coach puede proponer únicamente sobre replays ya compartidos; ve sus propuestas, mientras el manager puede revisar todas. SDR no propone ni modera. Ser SuperAdmin no concede lectura automática de transcripciones.

Un buen momento conserva cita exacta, turno, rama de origen, replay, título y explicación editorial. Industry, persona y producto proceden de la versión sellada, no de etiquetas arbitrarias del cliente. SPIN es una clasificación editorial explícita. Una objeción sólo puede etiquetarse si su código se planteó en la ruta compartida. No se añade detección IA automática ni puntuación nueva: las sugerencias automáticas eran opcionales en la especificación y las mejoras de IA quedan fuera de esta entrega.

Al crear, un manager publica directamente su selección; Coach crea `PROPOSED`. Confirmar produce `PUBLISHED`; retirar/rechazar produce `WITHDRAWN`, sin reactivación. La confirmación registra usuario/fecha y exige revisión esperada. UUID de creación, comparación de contenido y bloqueo de organización dan idempotencia y evitan duplicados por replay de petición; cambiar el contenido con el mismo ID se rechaza. Varios momentos editoriales distintos sobre un turno son admisibles.

## Persistencia y permisos

Migración Alembic `975d1408d700`, desde `374546a75919`, generada como revisión real y completada con DDL estático revisable. Se conserva una sola historia Alembic. Añade `learning_replays` y `learning_moments`: 33 tablas totales, de las cuales 30 tienen RLS ENABLE/FORCE y tres son catálogos RBAC estáticos de sólo lectura para runtime. Permisos del catálogo se incorporan con inserciones idempotentes; durante la iteración local se ejecutaron esas mismas inserciones después de aplicar inicialmente el DDL.

FK compuestas cierran organización, simulación, replay y turno/rama de origen. La aplicación proyecta la ruta efectiva; el guard de publicación comprueba fuente finalizada y referencias a turnos confirmados. El guard de momentos exige turno SDR, texto exacto, rama de origen, dimensiones y objeción pertenecientes a la copia compartida. Así, un turno heredado conserva su rama original aunque el replay tenga otra rama final.

RLS comprueba membresía/roles actuales en PostgreSQL, sin confiar en permisos de JWT o metadata editable. Las propuestas no son visibles al SDR. Retirar un replay invalida la lectura de sus momentos mediante la política del padre. Runtime puede insertar/leer, actualizar sólo `revoked_at` del replay y las columnas de moderación del momento; no tiene UPDATE de payload/citas ni DELETE. No hay grants nuevos de anon/authenticated/service_role o worker, funciones SECURITY DEFINER ni ampliación de RLS de las llamadas originales.

La copia pasa a ser contenido formativo de la organización: desactivar al autor original no la retira automáticamente. Un manager puede retirarla explícitamente. Revocar la membresía del espectador sí corta su acceso. Retirar significa ocultar, no borrar físicamente; retención/eliminación conjunta debe considerar esta copia del transcript y las citas. FK con cascada conservan la relación con la eliminación de simulaciones/turnos. El procedimiento operativo completo se revisa antes de producción.

## Frontend y límites

Rutas diferidas para biblioteca y replay; consultas por usuario/organización y `gcTime=0`, `no-store` y ninguna persistencia privada PWA. El visor reutiliza componentes de informe y llama SDR al participante, en lugar de atribuir sus respuestas al espectador. Selección por `turn` permite volver desde una tarjeta al contexto y resaltar el turno exacto. La publicación se gestiona desde el informe ordinario/de equipo; no aparece en informes de hiring.

El visor comprueba acceso cada diez segundos mientras está abierto y en los rechecks habituales de consulta. Un 403/404 oculta el contenido anterior y muestra estado de acceso retirado; esto no puede borrar copias ya descargadas o capturas realizadas por el usuario. Abrir el enlace sin sesión conserva su ruta durante el login en el estado del router, limitado a destinos internos `/replay/{org}/{id}` y su query; no acepta redirecciones externas ni persiste credenciales. No se implementa compartición externa, reproducción de audio, sesión en vivo o colaboración simultánea.

Filtros por SPIN, objeción, industria, persona y producto; búsqueda literal de título/cita y paginación de doce elementos. Los filtros de dimensiones muestran hasta 200 valores distintos publicados. Los listados de replays consultan sólo columnas de resumen y no cargan el JSON completo de cada informe. La revisión de volúmenes/planes/performance sigue en el 23; benchmarking en el 20 y guía completa de instalación/uso/admin en el 25.

Referencias primarias verificadas: [RLS de Supabase](https://supabase.com/docs/guides/database/postgres/row-level-security), [changelog de Supabase](https://supabase.com/changelog). El índice Markdown del changelog devolvió formato no admitido en web; se consultó su versión HTML. No se cambian SDK, Auth o configuración cloud.

Nota de inventario del Checkpoint 22 (2026-10-19): se corrige el conteo de RLS para distinguir tablas de datos y catálogos RBAC estáticos. No cambia la entrega ni su aprobación histórica; la comprobación real queda en [la auditoría de seguridad](../SECURITY_AUDIT.md).
