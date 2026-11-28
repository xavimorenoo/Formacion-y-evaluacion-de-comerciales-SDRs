# Roadmap y checkpoints

Fuente: especificación adjunta de Xavier. Estado a 2026-11-01: Checkpoints 0-20 validados manualmente; 21 cerrado en `febfc0b` tras verificación técnica y aprobación de Xavier. Checkpoint 22 cerrado en `7261a54` con aprobación de Xavier tras verificación técnica. Checkpoint 23 cerrado en `00ad1c3` con aprobación de Xavier tras verificación técnica propia del agente. Checkpoint 24 cerrado en 474acc4 con CI aprobada y validación técnica delegada por Xavier el 2026-10-31. Checkpoint 25 cerrado técnicamente el 2026-11-01 tras la validación manual delegada solicitada por Xavier. Desarrollo del roadmap 0–25 completado en su alcance; entrega 25 autorizada por Xavier el 2026-11-01 para commit/push a origin/main. CI de la entrega y preparación del lanzamiento son condiciones de publicación del servicio. Mejoras adicionales de voz/IA reservadas para versiones posteriores. Ninguna fase posterior se autoriza por la existencia de este roadmap.

## Regla de avance

En cada checkpoint: explicar alcance, implementar solo esa fase, ejecutar verificaciones pertinentes, enumerar archivos, justificar decisiones, dar comandos y checklist manual, proponer commit sin ejecutarlo, actualizar [PROGRESS](PROGRESS.md) y detenerse. El siguiente requiere `CONTINUAR CHECKPOINT N` o autorización equivalente de Xavier.

Si hay que corregir arquitectura de una fase validada, explicar el motivo y el alcance antes de modificarla. No hacer grandes refactors silenciosos. Los tests locales se añaden con cada funcionalidad; CI posterior no significa aplazar calidad.

## Fases y criterios de salida

| Nº | Checkpoint | Entrega acotada | Verificación principal |
| --- | --- | --- | --- |
| 0 | Discovery y arquitectura | Inspección, diagramas Mermaid, módulos, dominio, datos, flujo, estructura, ADRs y roadmap; solo documentación | Revisión de documentos, enlaces, formato, alcance y validación manual |
| 1 | Bootstrap del monorepo | backend/frontend/docs/infra; FastAPI, React, TypeScript, Vite, lint, formato, tests, `.env.example`, task runner, README; `/health` y `/ready`; UI de disponibilidad | Lint, tipos, tests de salud, build y conexión frontend/backend; sin dominio |
| 2 | Supabase + PostgreSQL + Redis | Stack local reproducible, Auth/Storage/Studio, Redis, worker base, SQLAlchemy, Alembic y conexión DB | Healthchecks, migraciones iniciales y persistencia tras reinicio; sin entidades futuras |
| 3 | Identity + Organizations + RBAC | Login/registro/sesión, JWT, usuarios, organizaciones, membresías, roles, permisos; selector/perfil mínimos y auditoría | Tests cross-tenant, revocación, JWT y controles de autorización backend |
| 4 | App shell y design system | Sidebar desktop, navegación móvil, layouts, tema, componentes accesibles, vacíos/carga/error, PWA inicial | Escritorio, móvil, teclado e instalación PWA; todavía sin simulación |
| 5 | Scenario domain | Escenario, borrador/versiones, brief, persona, facts/SPIN, grafo, ruido, contradicciones, objeciones, dificultad y persistencia | Invariantes, sellado, independencia de catálogos y FK; sin IA |
| 6 | Scenario Builder | UI manager de creación/edición/preview y publicación explícita; Draft/Published/Archived | Formulario, permisos, errores del grafo y nueva versión inmutable |
| 7 | Motor de simulación determinista | Start/turnos/estado, desbloqueo, reglas, resultados, eventos, snapshots y point of no return con fake | Llamada completa sin proveedor real; éxito y fracaso, no fuga y replay |
| 8 | Simulación texto end-to-end | Briefing, hipótesis, inicio, WebSocket, conversación, timer, fin y transcript con fake | Flujo E2E, reconexión, doble envío, timeout y payload público |
| 9 | LLM Provider | `LLMPort`, adaptador compatible, fake, configuración, timeout, retries, salida estructurada, prompts/logging y ProspectAgent | Contratos, filtrado factual, fallos y demo fake; smoke real separado |
| 10 | Conversation Analyzer | Preguntas abiertas/cerradas, pitch/reunión/pain, calidad, monólogo, descubrimiento posible y objeciones | Observaciones con evidencia, ambigüedad y reglas + análisis semántico |
| 11 | Coach | Triggers, intervención, explicación, pausa, Coach ON/OFF, rewind y ramas | Restauración exhaustiva, idempotencia, tiempo, padre conservado y point of no return |
| 12 | Evaluation Engine | Métricas deterministas y evaluación semántica con evidencia; jobs durables para evaluación completa | Pesos/SPIN, talk ratio, pain speaker, origen de facts, reunión, oportunidades, pérdida y Overall; idempotencia del worker |
| 13 | Post-call report | Score/SPIN, timeline, transcript anotado, gráficos de estado, coach, punto de pérdida, hechos, hipótesis/pain, reunión | Informe responsive, navegación evento-turno y permisos post-call |
| 14 | SDR Dashboard | Histórico, tendencias, SPIN, recientes, debilidades, asignaciones y comparativas iniciales | Consultas propias y filtros; solo datos de intentos reales |
| 15 | Manager Dashboard | Equipo, detalle SDR, SPIN agregado, comparaciones, debilidades, analítica de escenarios y asignaciones | Filtros y permisos de equipo; sin filtración entre empresas |
| 16 | Hiring / Candidate mode | Invitación, caducidad, 2-3 asignaciones, informe de candidato y comparación | Token de un uso, expiración, candidate aislado y política de resultados |
| 17 | AI Scenario Generator | Descripción -> borrador IA -> revisión -> edición -> validación -> publicación manual | Dependencias, balance SPIN, facts, outcomes, objeciones y consistencia; nunca autopublicar |
| 18 | Voice MVP | STT/TTS por ports, micro/permisos, streaming, transcripción, estados, latencia y fallback texto | Dispositivos, turnos, errores, consentimiento/Storage si se conserva audio |
| 19 | Spectator + Moment Library | Replay interno compartido, transcript anotado, momentos confirmados, filtros y permisos | Acceso/revocación y referencia correcta a turno/rama |
| 20 | Benchmarking | Misma versión en distintos momentos, comparación de intentos y progreso específico | Versiones y condiciones comparables; separar intentos asistidos |
| 21 | PWA production readiness | Instalación, updates, caching, fallback offline y UX móvil | iOS/Android/tablet/desktop; ninguna caché privada innecesaria |
| 22 | Seguridad | Auditoría IDOR, tenant leakage, JWT, acceso, Storage, inyección, XSS, CSRF si aplica, CORS, límites, secretos y subidas | Tests negativos y correcciones verificadas |
| 23 | Observabilidad y performance | Logging completo, almacenamiento consultable de `ai_runs`, latencia/uso IA, queries, jobs, WS y abstracción de errores | Medir antes de optimizar; registrar resultados y límites; preservar los metadatos que ya emiten los logs del 9 |
| 24 | CI/CD | GitHub Actions: backend lint/tipos/tests; frontend lint/tipos/tests/build; E2E y container build | Pipelines reproducibles; no publicación automática no autorizada |
| 25 | Production readiness | Revisión final de arquitectura, migraciones, backups, salud, despliegue, seguridad, observabilidad, rendimiento, escalabilidad, accesibilidad, responsive, PWA y docs; guía de instalación, uso y administración | Crear `docs/PRODUCTION_READINESS.md` y `docs/INSTALLATION_AND_USER_GUIDE.md`; comprobar las instrucciones desde una instalación limpia; no desplegar automáticamente |

## Guía de instalación, uso y administración

Petición de Xavier posterior al Checkpoint 2: mantener en Git un manual que permita instalar Pein y utilizarlo como usuario y como administrador. Su entrega completa se hace explícita en el Checkpoint 25 como `docs/INSTALLATION_AND_USER_GUIDE.md`, junto a la puesta en producción; no requiere un checkpoint adicional ni anticipar capacidades inexistentes.

El manual distinguirá la instalación y operación del servidor de la instalación PWA por el usuario. Cubrirá requisitos, configuración sin secretos, migraciones, primer administrador de plataforma, organizaciones y roles, alta/acceso/recuperación de cuentas, uso por perfil, actualizaciones, copias/restauración y resolución de problemas. Se contrastará con una instalación limpia y con cuentas reales de prueba de cada perfil, sin publicar credenciales en Git.

Hasta entonces, README e infra/README mantienen las instrucciones de desarrollo. El Checkpoint 3 documentará acceso y provisión de administradores locales; el 4 añadirá instrucciones de instalación PWA inicial y el 21 validará los pasos por dispositivo. El manual final integrará esas instrucciones ya verificadas.

## Datos demo y comparación

Introducir Acme Sales y usuarios de desarrollo cuando identidad/organizaciones existan. En el dominio de escenarios añadir ejemplos fácil/medio/difícil que cubran las cuatro capas SPIN, ruido, contradicción y dependencia. En el motor usar esos escenarios para recorridos deterministas completos. No se crean cuentas reales ni se envían invitaciones a terceros como parte de las semillas.

El dashboard inicial puede comparar intentos compatibles, pero la repetición planificada de benchmarks y su experiencia completa se implementan en el Checkpoint 20. Del mismo modo, PWA empieza en 4 y se endurece en 21; seguridad y observabilidad básica empiezan con los componentes, antes de sus auditorías dedicadas.

El 14 entrega lectura propia de asignaciones persistidas a versiones selladas y un provisionador exclusivo de QA local. Creación/cancelación desde manager y analítica de equipo permanecen en el 15. Asignación completada equivale a terminar una llamada de esa versión iniciada tras asignación, sin coach pendiente; no supone aprobar una competencia. Las tendencias iniciales muestran la muestra de hasta 500 intentos recientes del intervalo; el histórico es paginado. [ADR-008](decisions/ADR-008-own-analytics-and-versioned-assignments.md) documenta el alcance.

El 15 entrega lectura de equipo SDR activo e informes finalizados de solo lectura, creación/cancelación idempotente de asignaciones y comparación por versión/condiciones. [ADR-009](decisions/ADR-009-manager-analytics-and-readonly-reports.md) registra autorización, límites y catálogo acotado de 200 versiones para la revisión de performance del 23.

El 16 entrega invitación ligada al correo verificado, token de un uso conservado sólo como hash, caducidad hasta 30 días y batería de dos o tres versiones selladas. Candidate tiene un intento por asignación con Coach OFF y acceso exclusivo a sus pruebas. Resultados reservados por defecto; la opción de compartir requiere completar toda la batería y conservar la invitación vigente. Manager solicita evaluaciones duraderas y compara cohortes compatibles sin ranking. [ADR-010](decisions/ADR-010-candidate-batteries-and-result-policy.md) registra las decisiones. Benchmarking permanece en el 20 y la guía completa de instalación/uso/admin en el 25.

El 17 entrega generación síncrona de un borrador privado, revisión en el editor existente y confirmación explícita para publicar. Prompt y esquema separados, validación estructural de dependencias/SPIN/objeciones, procedencia inmutable y desenlaces editoriales que conservan el motor del 7. El proveedor no se ejecuta dentro de una transacción SQL y se reautoriza antes de persistir. El fake usa un caso ficticio fijo; la coherencia semántica requiere al manager. [ADR-011](decisions/ADR-011-ai-assisted-scenario-generation.md) registra decisiones y límites. Voz sigue en el 18 y la guía completa en el 25.

El 18 incorpora ports STT/TTS con API compatible configurable, micrófono y mute, envío de audio por bloques, transcripción revisable, reproducción de turnos confirmados, espera acotada con pausa de reloj y fallback a texto. Metadatos privados con RLS; sin conservar audio. El informe propio usa duración cuando toda la ruta efectiva tiene audio y señala cobertura parcial en llamadas mixtas. Fake explícito para QA. [ADR-012](decisions/ADR-012-provider-agnostic-voice.md) recoge límites de streaming, métricas y proveedores; [Checkpoint 18](checkpoints/CHECKPOINT-18.md) contiene checklist e inventario. Xavier aprobó su cierre/commit y el inicio del 19 el 2026-10-15. La guía completa permanece en el 25.

El 19 entrega publicación y retirada explícitas de copias internas del informe, transcript anotado y navegación a turnos, momentos publicados por manager o propuestos por Coach y confirmados por manager. Filtros SPIN/objeción/industria/persona/producto y paginación. RLS en dos tablas privadas nuevas, sin abrir simulaciones originales ni pruebas Candidate. Copias congeladas y retirada con ID irreversible; sin detección automática de momentos por IA. [ADR-013](decisions/ADR-013-internal-replays-and-editorial-moments.md) y [Checkpoint 19](checkpoints/CHECKPOINT-19.md) documentan decisiones y validación. Xavier validó manualmente el 19 y autorizó su cierre/commit y el inicio del 20 el 2026-10-16.

El 20 añade `BenchmarkScenario` como proyección de una versión sellada y las prácticas propias: repetición exacta, intentos numerados, evolución de Global/SPIN/dimensiones y series por condiciones observadas. Reutiliza inicio, asignaciones y evaluación existentes, sin tablas o migración nuevas. Lectura sólo propia; no añade un scheduler o comparación entre personas. [ADR-014](decisions/ADR-014-version-specific-benchmark-progression.md) y [Checkpoint 20](checkpoints/CHECKPOINT-20.md) documentan verificación y límites. Xavier validó manualmente el 20 y autorizó su commit y el inicio del 21 el 2026-10-16.

## Commits sugeridos por fase

No ejecutarlos automáticamente.

```text
0  docs: define initial Pein architecture and domain
1  chore: bootstrap backend frontend and development tooling
2  chore(infra): add local Supabase PostgreSQL and Redis stack
3  feat(auth): add organizations authentication and RBAC
4  feat(web): add responsive application shell and PWA foundation
5  feat(scenarios): implement sealed scenario domain model
6  feat(scenarios): add scenario builder and version publishing
7  feat(simulation): implement deterministic simulation engine
8  feat(simulation): add real-time text simulation experience
9  feat(ai): integrate provider-agnostic prospect agent
10 feat(ai): add evidence-based conversation analysis
11 feat(coaching): add explainable coach interventions and rewind
12 feat(evaluation): implement evidence-based SPIN scoring engine
13 feat(evaluation): add interactive post-call report
14 feat(analytics): add SDR performance dashboard
15 feat(analytics): add manager team analytics
16 feat(hiring): add candidate assessment workflows
17 feat(scenarios): add AI-assisted scenario generation
18 feat(voice): add provider-agnostic voice simulations
19 feat(training): add spectator mode and moment library
20 feat(training): add benchmark scenario progression
21 feat(pwa): harden mobile and offline experience
22 security: harden tenancy authentication and AI boundaries
23 feat(observability): add application and AI telemetry
24 ci: add automated quality and build pipelines
25 docs: complete production readiness review
```

## Fuera del alcance actual

CRM/Salesforce/HubSpot, leads reales, extracción desde URL, documentos/RAG, pgvector/embeddings, gamificación, achievements, itinerarios y certificaciones, cohorts, modelos/voces por tenant, idiomas adicionales, webhooks/API pública, SSO/SCIM, exportación analítica y LMS se preservan como opciones. No se implementan anticipadamente. No se añade cobro SaaS ni integración de pagos sin definir ese alcance.

## Alcance del 21

Instalación por navegador/dispositivo, actualizaciones con consentimiento por pestaña, llamadas protegidas, fallback público y caché limitada a recursos públicos. Worker generado probado en build de producción, con layout desktop/Android/iPhone/tablet emulado; instalación física y Safari/WebKit requieren revisión manual. Sin hosting elegido/despliegue ni trabajo de voz/IA. [ADR-015](decisions/ADR-015-controlled-pwa-updates-and-public-offline-shell.md), [Guía PWA](PWA.md) y [Checkpoint 21](checkpoints/CHECKPOINT-21.md). Cierre del 21 autorizado por Xavier tras verificación propia del agente el 2026-10-19; commit `febfc0b`. Las comprobaciones físicas no realizadas siguen identificadas.

## Alcance del 22

Auditoría de IDOR/tenant leakage, JWT, acceso, Storage, prompt injection, XSS, CSRF, CORS, límites, secretos y subidas. Endurecimiento acotado de transporte/identidad y parches de dependencias; sin alterar reglas del motor, puntuación o calidad de voz/IA. [Auditoría](SECURITY_AUDIT.md), [ADR-016](decisions/ADR-016-transport-budgets-and-expiring-identities.md) y [Checkpoint 22](checkpoints/CHECKPOINT-22.md). Cerrado en `7261a54` con autorización de Xavier para continuar con el 23.

El 23 añade `ai_runs` tenant, consulta de historial/uso por admin, métricas de HTTP/SQL/WS/jobs y abstracción de errores, sin exporters remotos. Mantenimiento explícito por organización y edad mínima de 30 días; cola best-effort con pérdida observable. Se mide antes de agrupar el contexto transaccional: 16→6 consultas por perfil y 12→1 para un lote de valores, conservando aislamiento LOCAL. [ADR-017](decisions/ADR-017-private-telemetry-and-measured-query-budgets.md) y [Checkpoint 23](checkpoints/CHECKPOINT-23.md) recogen resultados y límites. Xavier autorizó su cierre y el inicio del 24 el 2026-10-20; cerrado en `00ad1c3` tras verificar la base aprobada.

La preparación productiva del 25 incluye el inventario de [advisors locales](OBSERVABILITY.md#advisors-locales-y-trabajo-pendiente): fijar search_path de cinco guards existentes y revisar planes/carga antes de optimizar initplans o políticas permisivas. El resultado del 23 conserva 171 recomendaciones WARN y cero ERROR del advisor; no se presenta como una auditoría sin pendientes ni como prueba de carga.

## Alcance del 24

GitHub Actions orquesta los controles existentes, valida el contrato generado y usa un stack efímero local para integración/E2E/PWA. Cuatro jobs, acciones por SHA, permisos de lectura, proveedores fake y build de worker sin publicar. [CI/CD](CI_CD.md), [ADR-018](decisions/ADR-018-readonly-ci-and-local-stack-isolation.md) y [Checkpoint 24](checkpoints/CHECKPOINT-24.md) documentan verificación y límites. La protección de ramas y el primer run remoto se revisan tras publicar; no hay push, despliegue ni inicio del 25 automático.
