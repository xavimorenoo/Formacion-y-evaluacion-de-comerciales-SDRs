# ADR-006 — Pausas del coach y tiempo acumulado de práctica

Fecha: 2026-10-03. Estado: implementado en el Checkpoint 11; pendiente de validación manual.

## Contexto

Reflexionar durante una intervención no debe consumir el tiempo disponible del escenario. Un reintento recupera ese tiempo desde el snapshot, pero conservar el esfuerzo de los intentos descartados permite analizar aprendizaje. La pérdida comercial y la pausa de reflexión tienen efectos diferentes.

## Decisión

El modo inicial es OFF y la elección queda en `SimulationStarted`. El participante puede cambiarlo con un comando auditado cuando no hay turno reservado. La política pura se inyecta mediante `CoachPolicyPort`; no hay otra llamada IA para recomendar.

Una intervención confirmada registra fecha/puntero y congela el reloj hasta una acción explícita. La llamada abierta usa `PAUSED_COACH`; una pérdida mantiene `ENDED`, resultado y rama cerrada, con la posibilidad de reintentar. Continuar o desactivar conservan sus consecuencias. El reloj terminal queda fijado al instante de cierre; resolver después el coach no añade una exclusión que reste otra vez su duración. Un timeout del escenario no habilita rewind.

Rewind restaura métricas, conocimiento/procedencia, objeciones, contadores, pain, errores, tiempo confirmado y punto de pérdida desde el snapshot autorizado. Semilla, versión e hipótesis pertenecen al mismo intento y permanecen fijas. Revisión y secuencia global crecen; el índice de conversación vuelve al prefijo. El padre queda descartado, su estado final se archiva y una hija hereda las posiciones exactas. [ADR-005](ADR-005-sealed-scenarios-and-rewind.md) define la conservación del historial.

`practice_seconds` suma el tiempo activo imputado a turnos SDR confirmados de todas las ramas y nunca retrocede. Excluye pausas/generación; no mide todo el tiempo de pared ni duración de habla. `rewind_count` conserva cuántas veces se reintentó. Los logs de IA permanecen; contabilidad durable de uso/coste llega en el 23. No se inventa coste cero.

## Consecuencias y validación

La pausa puede sobrevivir a navegación, desconexión y reinicio porque su fuente de verdad es PostgreSQL. El rewind puede recuperar tiempo del último intento, incluyendo su preparación; no es un nuevo benchmark ni reinicia todos los contadores. El transcript/contexto de agentes usa el linaje efectivo, mientras la auditoría conserva todos los sufijos.

Revisión esperada, bloqueo, hash y UUID protegen contra carreras y reintentos duplicados. FK diferidas conservan referencias al commit y permiten eliminar íntegramente un conjunto de pruebas con el rol privilegiado. El runtime carece de borrado y edición de linaje. Tests puros y reales verifican restauración, pausas prolongadas, terminalidad, ramas anidadas, reservas concurrentes e idempotencia; Playwright comprueba los controles en escritorio y móvil.
