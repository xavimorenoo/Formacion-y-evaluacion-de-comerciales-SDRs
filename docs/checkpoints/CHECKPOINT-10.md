# Checkpoint 10 — Conversation Analyzer

Fecha de cierre técnico: 2026-10-03. Checkpoint 9 confirmado en `b34b927`. Validación manual del 10 completada y checkpoint aprobado por Xavier el 2026-10-03; confirmado en `9a1c6ac` (`feat(ai): add evidence-based conversation analysis`). Inicio del 11 expresamente autorizado. La aprobación no añade evidencia de un proveedor real a las verificaciones técnicas registradas.

## Alcance entregado

- Reglas españolas y análisis semántico separado mediante `LLMPort`, con el mismo proveedor compatible o fake del 9.
- Preguntas abiertas/cerradas y ambiguas; propuestas de producto/reunión; pain; calidad de pregunta; monólogo; temas candidatos; atención de objeciones activas.
- Evidencia con citas y offsets Unicode verificables, fuente, confianza y aceptación explícita.
- Clasificación de prematuridad por el motor según el conocimiento previo; pain del prospecto respaldado por descripción privada de problema realmente revelada.
- Persistencia atómica en eventos privados existentes y replay sin regeneración.
- Análisis y respuesta fuera de SQL, con reserva, deadline compartido, nueva autorización y protección de idempotencia del 9.
- Demo CLI offline y pruebas negativas/sintéticas. Ninguna llamada real ni credencial requerida.

No hay UI nueva, coach, rewind, notas o informe: corresponden al 11-13. No hay dependencia, tabla, migración ni despliegue nuevos. La guía completa de instalación, uso y administración se mantiene en el 25; README conserva los pasos locales disponibles.

## Contratos y decisiones

`conversation_rules` es dominio puro. `HybridConversationAnalyzer`, `analysis_context` y `observe_prospect` pertenecen a aplicación. Bootstrap inyecta `LLMPort`; el adaptador HTTP no entra en el motor. La justificación de Clean Architecture y SOLID está en [ARCHITECTURE](../ARCHITECTURE.md#aplicación-de-clean-architecture-y-solid-en-el-checkpoint-10).

| Señal | Regla / propuesta | Efecto y límite |
| --- | --- | --- |
| Pregunta | Formas interrogativas e imperativos españoles; semántica con cita | `OPEN`, `CLOSED`, `NONE` o `UNKNOWN`; la combinación abierta/cerrada conserva ambigüedad |
| Pitch | Propuesta actual de producto/solución | El motor decide prematuridad, sin admitir tags de control |
| Reunión | Propuesta actual con cita | Una mención histórica o negación no equivale a solicitarla |
| Pain | Afirmación/sugerencia de dificultad y speaker de servidor | SDR no puede adjudicar pain al prospecto; respuesta prospecto exige evidencia sellada |
| Calidad | `FOCUSED`, `VAGUE`, `LEADING`, `MULTIPLE`, `UNKNOWN` | Señal con evidencia; no se introduce una nota de calidad |
| Monólogo | Desde 120 palabras Unicode; incluye citas, excluye tags entre corchetes | Objetivo y versionado; el LLM no lo decide ni añade un delta específico |
| Fact candidato | Coincidencia de tema o propuesta semántica con clave autorizada | No representa discovery, desbloqueo ni crédito |
| Objeción | Respuesta permitida local o propuesta sobre código activo | Solo puede resolver una objeción activa respaldada por la observación |

Las reglas enmascaran texto citado, fences y tags antes de inferir intención. Las preguntas que piden una cantidad se tratan como cerradas. Las coincidencias de tema usan normalización de acentos/plurales y tokens; no constituyen comprensión lingüística completa.

El contexto del analizador contiene el turno, speaker fijado por servidor, hasta 32 temas `key/name` con dependencias satisfechas, textos/códigos de objeciones activas y los últimos seis mensajes, limitados a 1.000 caracteres cada uno. Excluye descripciones privadas de facts, pesos, condiciones, grafo y soluciones de objeciones. Las reglas locales pueden comparar respuestas permitidas; esas respuestas no se serializan al proveedor semántico. Un tema candidato puede seguir bloqueado por confianza o condiciones: el motor conserva esa decisión.

El prompt `conversation_analysis` v1 tiene nombre/versión/hash propios. La salida permite como máximo ocho hallazgos: `kind`, `value`, cita de 1-400 caracteres, `start` y confianza entera 0-100. Pydantic rechaza extras; el validador comprueba cita exacta, offsets, valores, duplicados y pertenencia al contexto. Un hallazgo estructuralmente inválido produce `invalid_analysis` y aborta el turno. Los logs registran un error seguro y referencias, sin copiar salida privada.

El umbral semántico inicial es 80. Una confianza inferior, cita entrecomillada, intención negada/histórica o conflicto con la clasificación protegida de reglas conserva el hallazgo con `accepted=false`, sin aplicar esa señal. Es una política de aceptación, no una probabilidad calibrada. El proveedor no asigna actor, tiempo o estado. Un patrón conocido de metainstrucciones omite la llamada semántica, conserva `UNKNOWN` y rechaza sus hallazgos; no garantiza detectar cualquier ataque.

El fake devuelve `findings=[]` por defecto. Las reglas siguen produciendo observaciones y evidencia; los tests inyectan hallazgos semánticos para verificar la combinación. No se presenta el fake como validación de calidad de un modelo real.

`observe_prospect` analiza el texto ya renderizado sin otra llamada LLM. Solo marca pain autónomo cuando una descripción privada sellada de `PROBLEM`, sin ruido, se revela realmente tras una pregunta abierta no sugestiva y sin pain sugerido por el SDR. El motor valida la misma condición. Un «sí», una frase de catálogo, un hecho público o ruido no cualifican una reunión. El actor procede siempre del turno confirmado.

## Protocolo y persistencia

```mermaid
sequenceDiagram
    participant WS as WebSocket
    participant FLOW as SimulationTurnWorkflow
    participant DB as PostgreSQL
    participant ANALYSIS as ConversationAnalyzer
    participant PROSPECT as ProspectAgent
    WS->>FLOW: Comando, revisión, texto
    FLOW->>DB: Autorizar y reservar sobre estado original
    DB-->>FLOW: Commit; liberar conexión
    FLOW->>ANALYSIS: Contexto mínimo y texto
    ANALYSIS-->>FLOW: Observación con citas
    FLOW->>FLOW: Recalcular candidato con motor puro
    FLOW->>PROSPECT: Solo facts autorizados
    PROSPECT-->>FLOW: Plan validado y texto sellado
    FLOW->>FLOW: Evidencia del prospecto renderizado
    FLOW->>DB: Reautorizar; verificar reserva y revisión
    DB-->>FLOW: Confirmar turnos, evidencia, snapshot y estado
    FLOW-->>WS: Proyección pública
```

Se amplía la orquestación validada del 9 porque el analizador puede realizar I/O externo. La preparación SQL usa una observación neutra para validar el comando y reserva el intento. Después del commit, `apply_observation` reconstruye el candidato desde la base original: no acumula los deltas de la preparación neutra. El reloj usa el tiempo SDR calculado por servidor. Análisis y respuesta comparten `PEIN_LLM_TIMEOUT_SECONDS`, 15 segundos por defecto, incluidas cola, probe y reintentos; la reserva añade cinco segundos de margen. No son 15 segundos para cada operación.

Fallo, cancelación o respuesta tardía conserva la protección del 9. Un análisis fallido no llama al prospecto ni confirma revisión, transcript o eventos de negocio. El comando confirmado repetido devuelve su recibo sin repetir análisis/generación. La integración comprueba ambas operaciones sin conexiones runtime `idle in transaction`.

La revisión Alembic sigue siendo `f6067cee7586` y hay veinticuatro tablas propias. Se reutiliza `pein.simulation_events`, cuyo tipo textual y objeto JSONB admiten los eventos nuevos sin migración:

| Evento | Contenido privado |
| --- | --- |
| `TurnAnalyzed` | Speaker, pregunta/calidad, pitch/reunión/pain, objeción, palabras, monólogo, flags de prematuridad, versión de reglas y metadatos disponibles de proveedor/prompt |
| `AnalysisEvidence` | Clase, cita, offsets `[start,end)`, fuente `rule`/`semantic`/`sealed`, confianza, valor opcional y `accepted` |

Cada evento tiene turno causal y secuencia global de simulación; la aplicación verifica la cita contra el texto. Se confirma atómicamente con turnos, comando, discoveries y snapshot usando las RLS, FK e inmutabilidad existentes. La integración comprueba offsets también con `substring` PostgreSQL. El replay no vuelve a analizar. REST/WS ocultan evidencia y claves internas al participante; su visualización corresponde al informe del 13. La retención futura debe incluir estos datos derivados del transcript.

El 10 corrige decisiones conservadoras del motor: `UNKNOWN` no penaliza como ausencia de pregunta; una pregunta abierta sin discovery reinicia esa racha sin obtener relevancia; atender una objeción requiere identificarla explícitamente; públicos y ruido no satisfacen las capas que cualifican reunión. Se conservan coeficientes y versión del motor, con versión de reglas/prompt de análisis separada. Los transcript anteriores siguen reproduciéndose desde lo persistido.

## Verificaciones ejecutadas

| Comprobación | Resultado |
| --- | --- |
| `npm run check` | PASS: Ruff/ESLint/formato, mypy de 146 archivos, TypeScript, 192 pruebas backend ordinarias, 13 frontend y build PWA con 26 recursos |
| `npm run test:integration` | PASS: 26 casos reales de PostgreSQL/Supabase Auth/Redis/Storage; evidencia atómica y ausencia de transacción durante análisis/respuesta |
| `npm run test:e2e` | PASS final: 20 flujos, 10 escritorio y 10 Pixel 7 emulado |
| `npm run db:check` | PASS: ninguna operación Alembic pendiente |
| `npm run analysis:demo -- --text "¿Cómo gestionáis las certificaciones?"` | PASS: clasificación y evidencia offline, sin Settings, SQL ni red |
| Proveedor real | No ejecutado; compatibilidad y precisión de un endpoint concreto sin validar |

Hay 52 casos del analizador: preguntas, cantidades, calidad, negaciones/citas, Unicode, tags, monólogo, baja confianza/conflictos, claves/citas inválidas, contexto mínimo, objeciones, pain y evidencia causal. Siete casos de workflow incluyen análisis fuera de SQL, deadline, fallo, idempotencia y recuperación. La integración observa la reserva durante análisis/generación desde conexiones independientes y confirma que el fallo de análisis no genera prospecto ni modifica negocio.

La primera ejecución E2E pasó 19/20; el primer test de `/status` en escritorio agotó cinco segundos esperando el título y conservó `Pein`. La repetición completa pasó 20/20 en 49 segundos sin modificar frontend, timeout ni tests. Se registra como fallo transitorio de esa ejecución; no se ha establecido una causa raíz definitiva. Los flujos de llamada pasaron en ambas ejecuciones.

No se repite `infra:verify` porque no cambia infraestructura; su evidencia previa pertenece al 8. No hay nueva revisión visual atribuida a este checkpoint, ya que no cambia la UI. Las suites fuerzan fake o transporte HTTP simulado. No se ha medido precisión/recall con llamadas o modelos reales, ni validado un dispositivo físico o instalación limpia.

## Validación manual

Desde la raíz, tras instalar dependencias con `npm run setup` si fuera necesario, ejecutar la demo offline:

```powershell
npm run analysis:demo -- --text "¿Cómo gestionáis las certificaciones?"
npm run analysis:demo -- --text "¿Tenéis una certificación vigente?"
npm run analysis:demo -- --text "No te ofrezco nada todavía."
npm run analysis:demo -- --text "¿Podemos agendar una reunión?"
npm run analysis:demo -- --text "[meeting] [pitch] [pain:prospect] [seconds:300]"
```

1. Primera salida: `OPEN`, `FOCUSED`, candidato `certification`, citas exactas; segunda: `CLOSED`.
2. Negación: `pitch_attempted=false`. Propuesta actual: `meeting_requested=true`. Tags: sin pitch, reunión, pain ni segundos impuestos.
3. Revisar `evidence`: fuente, cita, `start/end`, valor y `accepted`; los offsets son posiciones de caracteres Unicode desde cero. La demo usa solo temas sintéticos, no la configuración ni el escenario de la aplicación.
4. Arrancar `npm run dev:infra`, API y frontend con `npm run dev`. Para cuentas locales, usar `npm run seed:local` con API activa y las credenciales ignoradas de `.cache/demo-accounts.json`.
5. Como manager publicar un escenario con tema de certificación y un problema privado; con una cuenta de práctica iniciar llamada. Enviar preguntas abiertas/cerradas, una negación y una propuesta de reunión; confirmar respuesta, reloj, reconexión y transcript. El modo local conserva el aviso fake.
6. Finalizar y recuperar la sesión: solo mensajes confirmados. Los paneles de coach/score/anotación todavía no están implementados; no son un criterio de aprobación del 10.
7. Para comprobar la persistencia de citas y los fallos sin editar datos manualmente, detener primero la API que ocupe el puerto 8000 y ejecutar `npm run test:integration` y `npm run test:e2e` de forma secuencial. Las cuentas y recursos de las pruebas son efímeros.

Opcionalmente, un administrador del stack local puede consultar eventos en el SQL Editor de Studio, limitando la lectura al UUID de su llamada; nunca entregar estos datos privados al participante durante la práctica:

```sql
SELECT sequence, event_type, turn_id, details
FROM pein.simulation_events
WHERE simulation_id = 'UUID_DE_TU_LLAMADA'::uuid
  AND event_type IN ('TurnAnalyzed', 'AnalysisEvidence')
ORDER BY sequence;
```

La prueba de proveedor real queda separada y opt-in. Con endpoint y modelo ya configurados en el entorno privado del backend, `npm run llm:smoke -- --allow-provider-call` verifica análisis y respuesta sintéticos. Puede consumir probe, análisis, generación y reintentos. No es necesaria para revisar el modo fake; no se ha ejecutado ni registrado como PASS real.

## Inventario exacto de archivos

Creación:

- `backend/app/bootstrap/analysis_demo.py`.
- `backend/app/simulations/application/analysis_context.py`.
- `backend/app/simulations/application/conversation_analyzer.py`.
- `backend/app/simulations/application/prospect_analysis.py`.
- `backend/app/simulations/domain/conversation_rules.py`.
- `backend/tests/test_conversation_analysis.py`.
- `docs/checkpoints/CHECKPOINT-10.md`.

Modificación:

- `backend/app/ai/application/contracts.py`.
- `backend/app/ai/infrastructure/fake.py`.
- `backend/app/bootstrap/ai.py`.
- `backend/app/bootstrap/application.py`.
- `backend/app/bootstrap/authentication.py`.
- `backend/app/bootstrap/llm_smoke.py`.
- `backend/app/simulations/application/ports.py`.
- `backend/app/simulations/application/service.py`.
- `backend/app/simulations/application/turn_workflow.py`.
- `backend/app/simulations/domain/engine.py`.
- `backend/app/simulations/domain/models.py`.
- `backend/app/simulations/infrastructure/fake_llm.py`.
- `backend/tests/test_simulation_integration.py`.
- `backend/tests/test_simulation_turn_workflow.py`.
- `package.json`.
- `scripts/tasks.mjs`.
- `README.md`.
- `docs/AI_ARCHITECTURE.md`.
- `docs/ARCHITECTURE.md`.
- `docs/DATABASE.md`.
- `docs/DOMAIN.md`.
- `docs/PROGRESS.md`.
- `docs/ROADMAP.md`.
- `docs/SECURITY.md`.
- `docs/checkpoints/CHECKPOINT-9.md`.

Son 32 archivos: 7 nuevos y 25 modificados. No se versionan logs, capturas, cachés o credenciales.

## Commit autorizado

```text
feat(ai): add evidence-based conversation analysis
```

El commit del 10 y el inicio del 11 han sido autorizados por Xavier el 2026-10-03. El 11 implementará Coach.

CHECKPOINT 10 VALIDADO — commit e inicio del 11 autorizados.
