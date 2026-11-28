# ADR-010 — Baterías de candidatos y política de resultados

Fecha: 2026-10-10. Estado: implementada, validada manualmente y aprobada por Xavier junto al Checkpoint 16.

## Contexto

La selección requiere evaluar candidatos con un conjunto definido de simulaciones sin concederles acceso al equipo, al catálogo privado ni a la analítica de SDRs. Se reutilizan el motor del 7-11, la evaluación duradera del 12, la proyección validada del 13 y las cohortes comparables del 15.

## Decisión

OrganizationAdmin y SalesManager reciben `hiring.manage`. Una invitación contiene nombre, correo normalizado, dos o tres versiones selladas distintas y caducidad futura de hasta 30 días. El token aleatorio de 256 bits se devuelve una sola vez; sólo su SHA-256 se persiste. La UI lo incluye en el fragmento del enlace, lo retira de la URL y lo conserva en memoria. El token se envía en el cuerpo autenticado, nunca como parámetro de API. El manager comparte el enlace; este checkpoint no envía correo.

La aceptación exige el correo del JWT verificado por Auth y consume la invitación transaccionalmente. Puede crear exclusivamente una membresía Candidate del usuario actual. No convierte personal ni reactiva miembros. RLS y un trigger con privilegios del invocador verifican invitación/correo/caducidad; no hay SECURITY DEFINER. Bloqueo de organización, reautorización y restricciones únicas coordinan aceptación, inicio, revocación y cambios de membresía. Crear la invitación bloquea los escenarios contra archivo concurrente.

Cada asignación se liga permanentemente a una llamada de esa versión y membresía, con Coach OFF. Repetir el inicio devuelve el mismo ID, no crea otro intento. Expirar o revocar impide iniciar, reanudar, avanzar y consultar resultados; no borra la evidencia del manager. Una llamada ya iniciada conserva su mundo sellado aunque el escenario se archive. El estado de una batería expirada/revocada sigue visible a su destinatario para explicar la ausencia de acciones.

`WITHHELD` reserva resultados al manager por defecto. `AFTER_COMPLETION` permite al candidato sus informes sólo tras finalizar las dos o tres llamadas y mientras la invitación siga vigente. API y política SELECT de evaluación hacen cumplir esa condición. La política de lectura ordinaria exige propietario y rol ordinario actual activo, evitando una vía alternativa para Candidate. Candidate no solicita jobs ni accede a report/evaluation ordinarios. Manager solicita jobs idempotentes de pruebas cerradas; leer un informe no solicita una evaluación.

`HiringService` coordina ciclo de vida sobre ports; `HiringReports` autoriza y reutiliza `PostCallReports.project`. `AssessmentAccess` es un port específico que extiende la autorización del runner sólo para una simulación asignada, sin añadir práctica o lectura general al rol Candidate. Dominio inmutable y validaciones puras; SQL, Auth y FastAPI fuera de aplicación. No se modifica scoring, prompts o worker.

Comparación de dos a veinte baterías seleccionadas, por membresía real, versión exacta, rúbrica, asistencia y estado/proveedor/modelo semántico. Sólo resultados válidos y compatibles; orden por nombre, sin ranking. Baterías del mismo candidato no fabrican dos personas. Dos tablas privadas nuevas, RLS forzada, claves foráneas compuestas, grants UPDATE limitados a columnas de aceptación/revocación/vinculación y sin DELETE runtime. El worker conserva sus grants anteriores.

## Consecuencias y límites

La expresión explícita de visibilidad de simulaciones se conserva dentro de una función STABLE SECURITY INVOKER, con search_path fijado y EXECUTE sólo runtime. No elimina checks de propietario ni bypass de RLS. La barrera de PL/pgSQL evita expansión reiterada de subplanes: el probe local de lectura vacía de turnos pasa de 426,379 ms de planificación a 23,782 ms. No es un benchmark de producción; el 23 sigue revisando performance con volúmenes representativos.

La UI elige las últimas versiones publicadas del catálogo existente; la API admite cualquier versión sellada y activa autorizada. Roster paginado de veinte y comparación de hasta sesenta llamadas; revisión de consultas/catálogo para empresas grandes en el 23. No hay reintentos adicionales, reemplazo de batería, ranking de contratación ni conclusiones automáticas de aptitud. Las métricas fake no acreditan rendimiento de un proveedor real. Guía final de instalación/uso/admin en el 25.
