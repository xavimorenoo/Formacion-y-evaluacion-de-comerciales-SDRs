# ADR-008 — Analítica propia y asignaciones por versión

Fecha: 2026-10-09. Estado: implementada para revisión del Checkpoint 14.

## Contexto

El SDR necesita retomar llamadas, consultar históricos y entender su evolución a partir de evaluaciones reales. El replay completo es demasiado amplio para una lista y no debe exponer datos de otras personas. El dashboard de equipo corresponde al 15 y el flujo completo de benchmarks al 20. Todavía no existía persistencia de asignaciones.

## Decisión

Crear un módulo de lectura `analytics` con aplicación dependiente del port `ParticipantAnalytics`, agregación pura y adaptador SQL. Reutilizar autorización `simulation.read_own`, RLS y las fuentes `simulations`, `scenario_versions`, `scenarios` y `evaluation_jobs`; no materializar otra copia de puntuaciones ni recalcular la rúbrica. Verificar coherencia del resultado antes de agregarlo. No ejecutar jobs desde el dashboard.

Separar series por rúbrica, asistencia y evaluador (estado semántico/proveedor/modelo). Comparaciones iniciales requieren además la misma versión sellada. Comparar primera y última evaluación compatibles de la muestra; medias SPIN excluyen null. Las observaciones de debilidad semántica requieren NEEDS_WORK aceptado y cita; fake conserva ausencia de evaluación. Mostrar denominadores y condiciones.

Paginación de 20 para histórico y agregación de las 500 filas más recientes por intervalo, con total real y aviso de recorte. Fecha de inicio como eje, UTC en filtros y límite de 366 días. El histórico puede consultar páginas anteriores a la muestra. Evitar N+1 de replays y añadir índice de participante/fecha. Una agregación SQL completa, cursores o series materializadas requerirán medición en el 23; no se introducen antes de necesitarse.

Persistir asignaciones a una versión sellada con referencias compuestas a empresa/membresías. Runtime sólo lee sus asignaciones. Exponer preparación por versión opcional dentro del briefing existente, validando versión/escenario/empresa. Compleción derivada de llamadas de esa versión iniciadas tras asignación, cerradas y sin coach pendiente, independiente de score y filtros del histórico. Creación UI/API por manager se implementa en el 15. Provisionar QA mediante CLI estrictamente local, coherente con administración local existente.

## Consecuencias

No hay tablas de métricas duplicadas, dependencias nuevas o cambios del motor/evaluador. Falta de evaluación permanece explícita. Las comparaciones de versiones/condiciones diferentes no se muestran como progreso equivalente. La muestra es una limitación visible y el gráfico descriptivo no demuestra causalidad.

Una tabla privada nueva y una migración Alembic. La asignación puede apuntar a una versión anterior a la última; archivado del escenario impide preparación. No hay gestión de asignaciones por manager todavía, ni ranking, exportación, historial de candidato o acceso de equipo. La sesión y los resultados siguen exclusivamente en memoria frontend.
