# ADR-003 — IA detrás de ports y control factual del motor

Fecha: 2026-09-09. Estado: aceptado al validar el Checkpoint 0 e iniciar el Checkpoint 1 el 2026-09-09.

## Contexto

El motor debe funcionar con cloud, endpoints compatibles y servidores vLLM. Debe probarse y demostrarse sin consumo real. Un único prompt no puede ser simultáneamente prospecto, analizador, coach, evaluador y generador fiable.

## Decisión

Separar esas responsabilidades y usar `LLMPort` para I/O con contratos estructurados. Primer proveedor real: `OpenAICompatibleLLMAdapter`; fake determinista antes de la integración. STT/TTS/embeddings se introducirán detrás de sus propios ports cuando llegue su fase.

El motor autoriza facts y acciones. El LLM propone un plan; el texto factual se compone con variantes selladas validadas, sin entregar prosa factual libre al usuario. Los análisis semánticos exigen evidencia y no actualizan por sí solos estado ni puntuación. Versionar prompts, modelos efectivos y resultados aceptados.

## Alternativas y consecuencias

Un SDK concreto dentro del dominio dificulta sustitución y pruebas. Texto libre restringido únicamente por prompt mejora flexibilidad conversacional, pero no garantiza fidelidad a hechos ni ausencia de filtración. Un validador LLM tampoco convierte esa garantía en absoluta.

La propuesta sacrifica parte de la libertad verbal y exige más variantes de contenido para proteger el escenario. El grado de naturalidad debe probarse antes de aceptar el Checkpoint 9. Las capacidades difieren entre endpoints compatibles; se verifican en el adaptador. Reproducir usa respuestas/observaciones registradas, no regeneración.

## Validación posterior

Fake sin red en 7; contratos, timeout, filtrado y capacidades en 9; evidencia del análisis en 10; evaluación híbrida en 12. Ver [arquitectura de IA](../AI_ARCHITECTURE.md). No se elige un modelo ni se solicitan credenciales ahora.
