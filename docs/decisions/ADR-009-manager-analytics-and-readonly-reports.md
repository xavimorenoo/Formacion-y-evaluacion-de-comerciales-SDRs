# ADR-009 — Analítica de manager e informes de solo lectura

Fecha: 2026-10-10. Estado: aceptada y validada por Xavier en el Checkpoint 15. Complementa [ADR-008](ADR-008-own-analytics-and-versioned-assignments.md).

## Contexto

El manager necesita acompañar al equipo y asignar prácticas sin obtener controles sobre llamadas ajenas. La lectura propia del 14 y el informe del 13 ya fijan coherencia de versión/rama/revisión y condiciones de cierre. Ampliar la visibilidad del padre SQL exige revisar las políticas que usaban esa visibilidad para conceder escrituras.

## Decisión

OrganizationAdmin y SalesManager reciben `analytics.read_team` y `assignments.manage`. Sólo participan membresías activas con rol SDR de la empresa seleccionada. Candidate es incompatible con otros roles; su experiencia permanece en el 16. Coach sigue sin permiso de equipo. El backend reautoriza cada petición; RLS comprueba además el rol actual del actor y del destinatario.

`analytics` amplía su dominio inmutable con funciones puras de agregación. Los ports `TeamAnalytics`, `AssignmentRepository` y `TeamReportReader` separan lectura, escritura e informe. `ReadTeamDashboard`, `ManageAssignments` y `ReadTeamReport` componen autorización y esos contratos. Los adaptadores SQL y la inyección permanecen en infraestructura/bootstrap. No se modifica el motor, la rúbrica, el proveedor ni el worker.

Las consultas aplican tenant explícito y RLS ordinaria, sin SECURITY DEFINER. Hasta 500 intentos recientes por muestra; totales completos del intervalo y aviso de truncamiento. Equipo y asignaciones usan páginas independientes de 20. Se añade índice por empresa/fecha/ID. Una serie agrupa rúbrica, asistencia y estado/proveedor/modelo semántico. SPIN promedia valores no nulos y muestra intentos y personas. La media general pondera intentos; la comparación muestra la media de cada SDR, exige dos personas, misma versión y mismas condiciones y ordena por nombre, sin ranking. Debilidad común: NEEDS_WORK aceptado con cita, en al menos dos SDRs; deduplicación por persona/llamada/criterio y ejemplos de personas diferentes.

El informe de equipo tiene endpoint y ruta propios. Su reader activa un contexto limitado al SDR seleccionado y a llamadas ENDED sin coach pendiente. Reutiliza la proyección validada del 13 después de autorizar ese acceso. Los endpoints ordinarios siguen siendo propios, incluidos POST/GET de evaluación. La UI de manager nunca solicita jobs, ni ofrece reanudación o controles de llamada. Un informe sin evaluación muestra esa ausencia; no simula un estado pendiente. Se refuerza `evaluation_own_insert` con la membresía propietaria para impedir que SELECT de equipo conceda INSERT sobre jobs.

La asignación exige SDR activo y versión publicada, sellada y no archivada de la misma empresa. El plazo opcional debe ser futuro y de hasta 365 días. Índice único parcial por empresa/SDR/versión con cancelación nula; repetición con el mismo plazo devuelve la asignación, con otro plazo genera conflicto. Cancelación idempotente y auditoría una sola vez por cambio. Runtime sólo recibe INSERT y UPDATE de `cancelled_at`, sin DELETE ni modificación del destino. Los estados/completitud mantienen la definición del 14, sin equivalencia a competencia aprobada.

Asignar y cambiar miembros toman el mismo advisory lock transaccional de empresa; se reautoriza tras esperar. El lock complementa el bloqueo de fila ya usado por administración: SalesManager no necesita UPDATE sobre organizaciones para coordinar estas operaciones. La creación bloquea además la fila del escenario hasta confirmar para coordinarse con archivo. No se conceden permisos adicionales de administración de empresa.

## Consecuencias y límites

Las queries del navegador se separan por usuario/empresa/SDR/filtros y se eliminan al desmontar. Una denegación oculta también opciones y formularios previamente obtenidos. Informes incluyen el participante en su query key, evitando compartir caché con el informe propio. Respuestas `no-store`, sin persistencia privada en PWA o localStorage.

Las asignaciones se filtran por nombre del destinatario, independientemente del intervalo/escenario/asistencia del histórico. El selector de publicación contiene hasta 200 versiones por título, con aviso si hay más; el endpoint de creación valida cualquier UUID de versión autorizado. Las opciones de escenario de equipo provienen de esas publicaciones y de la muestra; el detalle individual conserva las opciones de todos sus intentos. Ampliar el catálogo/paginación de versiones para empresas grandes queda registrado para la revisión de performance del 23.

Revocar el rol SDR retira sus datos de esta vista, aunque conserve intentos históricos; no es una vista de exmiembros. Una media entre escenarios distintos es descriptiva. No hay inferencia causal, ranking, exportación, benchmarking planificado ni contratación anticipada. La semántica fake mantiene N/A y no crea debilidades. Dispositivos físicos, calibración empírica, retención y hardening global siguen en sus checkpoints.

## Verificación

Pruebas puras de compatibilidad, nulabilidad, denominadores y evidencia; integración con PostgreSQL/RLS real para roles, tenant, revocación, informe finalizado, escritura de evaluación prohibida, asignación/cancelación/auditoría; UI para filtros, enlaces, confirmación y ocultación al revocar; recorrido de manager en escritorio y móvil emulado. Resultados y comandos en [Checkpoint 15](../checkpoints/CHECKPOINT-15.md).
