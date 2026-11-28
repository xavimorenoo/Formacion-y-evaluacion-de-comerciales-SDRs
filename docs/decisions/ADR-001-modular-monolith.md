# ADR-001 — Monolito modular con dependencias hacia el dominio

Fecha: 2026-09-09. Estado: aceptado al validar el Checkpoint 0 e iniciar el Checkpoint 1 el 2026-09-09.

## Contexto

Pein combina escenarios, conversación, coaching y evaluación con invariantes compartidas. Separar servicios desde el inicio añadiría coordinación de red y despliegue antes de conocer carga real. La especificación exige modular monolith, SOLID y Clean Architecture sin burocracia.

## Decisión

Un repositorio, backend modular, frontend React y base PostgreSQL de negocio. API y worker usan el mismo código en procesos separados. Cada módulo posee sus datos y expone casos de uso/consultas; dominio independiente de frameworks, infraestructura implementando ports y composición explícita en bootstrap.

Las transacciones se coordinan desde aplicación. Referencias entre contextos mediante IDs y contratos publicados, sin modelos ORM compartidos como entidades de dominio. `shared` se limita a necesidades transversales reales. No se crean capas vacías por plantilla ni repositorios genéricos.

## Alternativas y consecuencias

Microservicios permitirían desplegar cada parte separadamente, pero añaden consistencia distribuida y operación innecesarias para esta fase. Un backend sin límites sería más corto al principio y dificultaría proteger el motor de dependencias de UI/IA.

La propuesta permite extracción futura de servicios conservando contratos, pero no promete una separación gratuita: transacciones y proyecciones deberán revisarse si llega ese cambio. Las pruebas de límites de imports se añadirán cuando haya módulos reales. Ver [arquitectura](../ARCHITECTURE.md).
