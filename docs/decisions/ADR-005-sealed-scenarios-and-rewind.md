# ADR-005 — Versiones selladas e historial de simulación por ramas

Fecha: 2026-09-09. Estado: aceptado al validar el Checkpoint 0 e iniciar el Checkpoint 1 el 2026-09-09.

## Contexto

Cambiar un escenario no debe alterar llamadas existentes. El coach debe permitir reintentar sin perder el intento original. La evaluación necesita explicar por qué se reveló un hecho o se perdió la llamada y distinguir aprendizaje asistido de evaluación sin ayuda.

## Decisión

Publicación atómica de una versión inmutable con snapshots de contexto y contenido. La simulación referencia esa versión exacta y fija rúbrica, motor y política temporal. Ediciones posteriores crean otra versión.

Usar eventos append-only y snapshots suficientes solo para simulaciones. Cada turno confirmado registra causalidad, observaciones, hechos, estados y resultados. Rewind bifurca desde un snapshot, conserva el padre descartado y activa una hija. Replay resuelve el prefijo heredado y el sufijo propio sin volver a llamar a IA ni duplicar puntos.

Point of no return no se revierte al avanzar en una rama. Rebobinar a un snapshot previo puede evitarlo en la hija; el punto de pérdida permanece en el intento original. Un snapshot posterior lo hereda. Evaluación principal sobre ruta final, con intentos asistidos identificados; recalcular crea revisión nueva.

## Alternativas y consecuencias

Guardar solo el transcript pierde causas, reglas y restauración exacta. Borrar los últimos turnos al rebobinar elimina evidencia. Event sourcing completo de toda la plataforma añade complejidad sin utilidad equivalente en catálogos/usuarios.

Esta decisión implica validar linajes, controlar concurrencia y almacenar snapshots por turno. Los eventos y payloads necesitan versión y política de retención. «Inmutable» prohíbe edición funcional, no la eliminación autorizada de datos personales al vencer la retención. El coste se controlará con límites y medición antes de diseñar particionado.

## Validación posterior

Publicación y FK de versión en 5; estado, snapshots y eventos en 7; protocolo concurrente en 8; rewind exhaustivo en 11; puntuación de ramas y revisiones en 12. Ver [dominio](../DOMAIN.md) y [base de datos](../DATABASE.md).
