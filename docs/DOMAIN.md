# Modelo de dominio y flujo de simulación

Fecha: 2026-11-01. Estado: Checkpoints 0-20 validados manualmente; 21 cerrado en `febfc0b` tras verificación técnica y aprobación de Xavier. Checkpoint 22 cerrado en `7261a54` con aprobación de Xavier tras verificación técnica. Checkpoint 23 cerrado en `00ad1c3` con aprobación de Xavier tras verificación técnica propia del agente. Checkpoint 24 cerrado en 474acc4 con CI aprobada y validación técnica delegada por Xavier el 2026-10-31. Checkpoint 25 cerrado técnicamente el 2026-11-01 tras la validación manual delegada solicitada por Xavier. Desarrollo del roadmap 0–25 completado en su alcance; entrega 25 autorizada por Xavier el 2026-11-01 para commit/push a origin/main. CI de la entrega y preparación del lanzamiento son condiciones de publicación del servicio.


## BenchmarkScenario — Checkpoint 20

Es una proyección de una versión sellada y las simulaciones propias que la utilizan. Repetir crea otra simulación con identidad, fecha, hipótesis y evaluación independientes; no modifica la anterior ni equivale a rewind. El manager puede reutilizar asignaciones de versión exacta y plazos; no se crea un calendario automático.

Los intentos se numeran por inicio/UUID y conservan su lugar aunque no tengan evaluación válida. Series sólo con llamadas finalizadas, coach resuelto y evaluación completada validada; agrupan versión/hash, motor, asistencia/modo coach, modalidad y perfiles observados de voz/análisis/evaluación. Primer/último y diferencias se calculan dentro de cada serie y muestra. Un intento único o valores N/A no generan deltas ficticios. La evolución es observada, sin afirmar causalidad o equivalencia de condiciones no registradas. [ADR-014](decisions/ADR-014-version-specific-benchmark-progression.md).

## Replays y momentos — Checkpoint 19

`SharedReplay` es una copia interna explícitamente publicada de una llamada ordinaria finalizada y con coach resuelto. Conserva la proyección del informe y la evaluación completada disponible en ese momento; no se actualiza automáticamente. Manager publica una llamada propia o de SDR activo. Candidate y pruebas de selección están excluidos. Retirar la copia es irreversible para su ID y oculta también los momentos. La baja del participante original no retira por sí misma una publicación del equipo.

`GreatMoment` conserva una cita SDR exacta de la ruta efectiva y su turno/rama originales, además de explicación editorial y contexto sellado. SPIN es una etiqueta editorial; no cambia el scoring. Objeción sólo puede referir un código activado en el replay. Coach crea `PROPOSED`; manager confirma `PUBLISHED` o retira `WITHDRAWN`. Manager puede publicar directamente. Moderación exige revisión esperada; un momento retirado no se reactiva. SDR consulta publicados. Lectura y escritura requieren membresía vigente del actor, organización y capacidades; una URL no concede acceso. [ADR-013](decisions/ADR-013-internal-replays-and-editorial-moments.md).

## Voz — Checkpoint 18

Una captura pertenece a organización, simulación, rama y revisión; conserva transcripción original y metadatos, pero no modifica el mundo. Sólo un comando explícito del participante confirma texto y vincula la captura atómicamente. El texto editado pertenece al turno confirmado; la transcripción original permanece en su registro. Una captura ya vinculada no puede utilizarse en otro comando. Los replays idénticos conservan idempotencia.

Sólo un turno PROSPECT confirmado de la ruta efectiva admite síntesis. TTS no decide hechos, actos, score ni desenlace. El motor de texto y las reglas selladas siguen siendo los mismos. STT/TTS introducen una espera acotada del proveedor excluida del reloj, utilizando las leases existentes; grabar y revisar sí consumen tiempo.

`VoiceStatistics` es una proyección del informe propio: `COMPLETE`, `PARTIAL` o `NONE` según cobertura de turnos efectivos. Ignora capturas sin enviar y turnos descartados. Porcentajes por duración sólo con cobertura completa; el resto usa la aproximación por palabras. Duración de grabación incluye silencios y excluye mute; PROSPECT usa primera síntesis. No es detección de tiempo de habla ni prueba de escucha. Fake se marca explícitamente. Esta proyección no altera rúbrica, puntuaciones persistidas ni comparabilidad histórica. [ADR-012](decisions/ADR-012-provider-agnostic-voice.md).

## 1. Agregados e invariantes

| Agregado o concepto | Responsabilidad | Invariante principal |
| --- | --- | --- |
| `Organization` | Empresa y configuración | Todo dato empresarial pertenece a una organización |
| `OrganizationMembership` | Relación usuario-organización y permisos | Una membresía por pareja; permisos vigentes comprobados en backend |
| `Product`, `CompanyProfile`, `ProspectPersona` | Catálogos reutilizables | Editarlos no cambia una versión publicada |
| `Scenario` | Identidad, borrador editable y archivo | Publicar crea una versión nueva, no modifica una anterior |
| `ScenarioVersion` | Mundo sellado utilizado en una llamada | Contenido, persona, brief, facts y reglas inmutables |
| `Assignment` | Versión exacta asignada a una persona | No referencia «la última versión»; intentos y vigencia controlados |
| `Simulation` | Intento, participante, versión, rama activa y ciclo de vida | Una sola rama activa y una sola modificación concurrente |
| `SimulationBranch` | Camino de conversación y punto de bifurcación | Conserva padre, snapshot de origen e historial descartado |
| `CoachIntervention` | Trigger, evidencia, explicación y resolución | No revela el estado interno ni proporciona automáticamente la pregunta perfecta |
| `Evaluation` | Informe versionado de una rama terminada | Toda crítica semántica tiene evidencia y toda métrica una definición |
| `CandidateInvitation` | Acceso limitado y temporal a una evaluación de selección | No concede acceso general al equipo |
| `SharedReplay` | Copia publicada y revocable del informe final | Permiso vigente sobre la publicación interna; no abre el intento original |
| `GreatMoment` | Cita SDR confirmada y compartida internamente | Turno/rama efectivos de un replay vigente y moderación con revisión |

## 2. Qué se sella al publicar

Una versión copia los datos relevantes de empresa y persona; no resuelve referencias mutables durante una llamada. Desde el Checkpoint 5 guarda versión de esquema, hash SHA-256 del contenido canónico y autor/fecha de publicación. Versiones de reglas y rúbrica se incorporarán con el motor y la evaluación.

El paquete contiene:

- `PublicBrief`: empresa, sector, web, empleados, país, prospecto, cargo, descripción pública, producto ofertado y contexto razonablemente conocido.
- `ProspectPersona`: personalidad, paciencia inicial, escepticismo, verbosidad, sensibilidad al pitch, tolerancia a interrupciones, nivel técnico, orientación económica, resistencia y estilo.
- Facts, dependencias, objeciones, respuestas permitidas, presión temporal y dificultad. El motor del Checkpoint 7 evalúa sus condiciones y reglas sin modificar la versión.
- Parámetros efectivos de dificultad. Un preset fácil/medio/difícil se resuelve al publicar; cambiar el preset después no altera la versión.

La versión publicable implementada exige referencias existentes dentro de la misma versión, grafo sin ciclos ni dependencias propias, claves e IDs únicos, pesos y rangos válidos, al menos un fact privado puntuable y límites de ruido, objeciones y profundidad acordes a la dificultad. La persistencia valida pertenencia tenant y sella todo en una transacción.

`ScenarioDraft` es la frontera mutable del editor. Sus valores individuales mantienen los tipos y rangos del dominio, pero el borrador puede conservar temporalmente referencias incompletas o un ciclo para que la persona corrija el formulario. `validation_issues` enumera esos problemas y `to_version` exige el agregado completo antes de publicar. Una revisión entera positiva protege el guardado frente a ediciones concurrentes.

El estado del escenario se deriva de sus datos persistidos:

- `DRAFT`: no está archivado y todavía no tiene una versión sellada;
- `PUBLISHED`: no está archivado y tiene al menos una versión sellada;
- `ARCHIVED`: tiene fecha de archivo, con independencia de sus versiones previas.

Publicar es una acción explícita que crea el siguiente número de versión y nunca actualiza una versión anterior. El borrador puede seguir evolucionando para crear una versión posterior. Archivar bloquea guardado y publicación hasta restaurar el escenario; las versiones existentes conservan su identidad, hash y contenido.

La detección de conflictos arbitrarios entre reglas no se promete como un problema resuelto automáticamente. El lenguaje de condiciones está restringido y serializado como datos tipados, sin `eval`; los recorridos deterministas de éxito y fracaso se validan con el motor y el fake. Un cambio crea otra versión. Un escenario archivado no admite nuevas prácticas; las simulaciones históricas siguen resolviendo su versión exacta.

## 3. Facts y grafo de conocimiento

`ScenarioFact` contiene ID, clave estable dentro de la versión, nombre, descripción canónica, `spin_layer`, peso, categoría, `is_noise`, `is_public`, condiciones de desbloqueo, dependencias, contradicción con una afirmación pública y variantes permitidas de revelación.

`SpinLayer`: `SITUATION`, `PROBLEM`, `IMPLICATION`, `NEED_PAYOFF`. Un fact puede modelar ruido sin aportar puntos. Los IDs referidos por una regla siempre se resuelven en su versión; nunca mediante búsqueda global.

Las condiciones forman un árbol tipado limitado: `all`, `any`, comparación de estado, fact descubierto/revelado, objeción superada, observación de pregunta relevante y error ausente. Se limita profundidad y tamaño. No son código Python, SQL ni una expresión ejecutada con `eval`. Las dependencias indican si el prerrequisito exige descubrimiento por pregunta o basta con revelación; no se confunden ambas cosas. Para un fact privado también debe alcanzarse el `unlock_threshold` efectivo de confianza; el preset fácil reduce esa barrera y el difícil la eleva.

```mermaid
flowchart LR
    Q1[Pregunta sobre certificación actual] --> F1[Problema: certificación caducada]
    F1 --> GATE{Descubierto y confianza suficiente}
    Q2[Pregunta sobre consecuencias] --> GATE
    GATE --> F2[Implicación: contrato perdido de 180.000 EUR]
    F2 --> Q3[Pregunta sobre valor de resolverlo]
    Q3 --> F3[Need-payoff: recuperar elegibilidad]
    PUBLIC[Web: certificación vigente] -. contradicción sellada .-> F1
    NOISE[Ruido: cambio de oficina] -. sin puntuación .-> TRACK[Tiempo y turnos de ruido]
```

Ejemplo ilustrativo: F2 pesa 10 y requiere F1 descubierto y `trust >= 60`. Tener confianza suficiente sin una pregunta relevante no lo revela automáticamente. El dato público contradictorio es una afirmación atribuida a la web; no reemplaza la verdad sellada.

Cada fact pasa conceptualmente por `LOCKED -> ELIGIBLE -> REVEALED`. Ser elegible no significa haberlo mencionado. Solo después de una respuesta validada se registra revelación, evidencia y procedencia:

- `DISCOVERED_BY_QUESTION`: pregunta pertinente y condiciones satisfechas, con evidencia del turno SDR y de la respuesta.
- `VOLUNTEERED_BY_PROSPECT`: ofrecido sin esa evidencia de pregunta; requiere que la política permita ofrecerlo.

No se da crédito por una sugerencia del analizador ni por un fact incluido en el plan pero no pronunciado. Repetir una pregunta no suma el mismo peso otra vez. La elegibilidad puede variar con el estado; un hecho ya revelado sigue conocido en esa rama. Una pregunta posterior puede aportar evidencia de discovery más sólida sin duplicar el fact.

## 4. Estado, acciones y resultados

`ProspectState` contiene `interest`, `trust`, `patience`, `irritation` y `engagement`, inicialmente acotados a 0-100. También incluye tiempo activo consumido, contadores de preguntas cerradas/turnos sin preguntar, objeciones activas/superadas, facts conocidos y evidencia relevante. Las reglas fijan los deltas; una respuesta LLM no asigna directamente estos valores.

Ejemplos de reglas configurables: pregunta abierta pertinente aumenta confianza; implicación relevante aumenta interés; pitch prematuro reduce interés; tres preguntas cerradas reducen paciencia; monólogo reduce engagement; atribuir al prospecto un problema no verbalizado reduce confianza. Cada transición registra regla, observación y valores anterior/nuevo.

Las acciones del prospecto incluyen responder, pedir identificación u origen del teléfono, objetar, silencio, interrumpir, pedir email, rechazar/aceptar reunión y colgar. En texto son actos conversacionales y mensajes/eventos confirmados. El Voice MVP del 18 conserva turnos secuenciales; la interrupción simultánea de audio queda para versiones futuras. La información sobre origen del contacto debe estar en el escenario, o se contesta con una variante de desconocimiento, sin inventarla.

`SimulationStatus`: `CREATED`, `RUNNING`, `PAUSED_ERROR`, `ENDED`. El inicio persistido entra en `RUNNING`; `CREATED` y `PAUSED_ERROR` reservan transiciones de orquestación posteriores. La pausa de coach se incorporará con su propio contrato en el Checkpoint 11. Un fallo técnico nunca se etiqueta como fallo comercial.

`Outcome` separa `MEETING_BOOKED`, `QUALIFIED_MEETING_BOOKED`, `LOST` y `INCOMPLETE`. Una pérdida incluye `LossReason`: `BAD_OPENER`, `NO_INTEREST`, `EMAIL_BRUSH_OFF`, `EXISTING_PROVIDER`, `TRUST_LOST`, `TIME_EXPIRED`, `HANG_UP`, `NO_SHOW_MEETING` u `OTHER`. Un fin manual sin resolución es incompleto. `NO_SHOW_MEETING` solo se usa si el escenario modela explícitamente ese desenlace; no se infiere un suceso futuro real.

Reunión cualificada exige aceptación y criterios sellados, por ejemplo problema descubierto, pain verbalizado por el prospecto e implicación suficiente. Pedir email puede ser objeción recuperable o desenlace de pérdida según reglas; no siempre termina la llamada.

`PainSpeaker`: `SDR`, `PROSPECT`, `SHARED_AMBIGUOUS`. Una respuesta «sí» a «esto os hace perder clientes, ¿verdad?» no demuestra la misma verbalización que «ya hemos perdido dos clientes». Guardar spans y turnos exactos, sin deducir autoría del pain solo del último hablante.

Desde el Checkpoint 10, `observe_prospect` marca pain autónomo solo si el texto contiene la descripción privada sellada de un fact `PROBLEM` seleccionado para revelación tras una pregunta `OPEN` no sugestiva y sin pain sugerido por el SDR. El motor valida la misma condición. Pain léxico de una respuesta de catálogo, eco, hecho público o ruido no basta. El analizador recibe el speaker fijado por servidor; el LLM no puede adjudicar pain al otro hablante.

`PointOfNoReturn` registra turno, evento, instante, causa y regla. Es irreversible al avanzar dentro de una rama. Puede preceder al final de la conversación. Una mejora posterior no recupera la posibilidad de éxito de esa rama.

## 5. Motor y protocolo de un turno

`SimulationEngine` pertenece al dominio de simulaciones. Las transiciones, elegibilidad y condiciones son puras; el caso de uso `SimulationRunner` coordina ports. Un `TurnObservation` validado entra al motor con tipo de pregunta, intención, facts relevantes, errores, pain speaker y tiempo activo. La independencia del proveedor se prueba con fakes y fechas explícitas.

El analizador híbrido del 10 aplica reglas españolas y añade hallazgos semánticos mediante `LLMPort`. `QuestionKind.UNKNOWN` representa clasificación ambigua y no altera la racha de no-pregunta; una pregunta abierta sin descubrimiento reinicia esa racha sin obtener el bonus de relevancia. `QuestionQuality` distingue `UNKNOWN`, `FOCUSED`, `VAGUE`, `LEADING` y `MULTIPLE`. La señal de monólogo cuenta 120 palabras o más, incluyendo citas y excluyendo tags de control; no introduce todavía un delta o score específico. Los temas candidatos no son facts elegibles: el motor vuelve a comprobar confianza, condiciones y dependencias.

`TurnEvidence` conserva clase, offsets Unicode, cita exacta, fuente, confianza, valor opcional y aceptación. Baja confianza o conflicto produce evidencia rechazada, sin aplicar ese hallazgo. Las objeciones solo se resuelven cuando el análisis identifica su atención explícita. No se calcula calidad global ni evaluación posterior en esta fase.

```mermaid
sequenceDiagram
    participant SDR as SDR
    participant APP as Caso de uso
    participant DB as Repositorio
    participant ANALYZER as ConversationAnalyzer
    participant ENGINE as Reglas del motor
    participant PROSPECT as ProspectAgent
    SDR->>APP: Turno + command_id + revisión
    APP->>DB: Autorizar, comprobar duplicado y bloquear intento
    DB-->>APP: Estado y versión sellada
    APP->>ENGINE: Validar comando con observación neutra
    APP->>DB: Confirmar reserva con caducidad y liberar transacción
    APP->>ANALYZER: Texto y contexto mínimo
    ANALYZER-->>APP: Observaciones con evidencia
    APP->>ENGINE: Reconstruir candidato desde estado original
    ENGINE-->>APP: Estado candidato, actos y facts permitidos
    APP->>PROSPECT: Contexto filtrado
    PROSPECT-->>APP: Plan de respuesta estructurado
    APP->>ENGINE: Evidencia sobre texto del prospecto renderizado
    APP->>DB: Nueva transacción, reautorizar y verificar reserva/revisión
    APP->>ENGINE: Validar plan y resolver resultado
    APP->>DB: Confirmar turnos, eventos, snapshot y estado
    DB-->>APP: Commit con revisión nueva
    APP-->>SDR: Recibo confirmado
```

1. Al iniciar se comprueban `simulation.practice`, membresía, versión sellada y escenario activo; se fijan `pain_hypothesis`, semilla y versión de motor, y se crea la rama raíz con snapshot y eventos iniciales.
2. Cada turno comprueba primero el ID del comando. El mismo ID y hash devuelve el recibo confirmado; reutilizarlo con otra revisión o texto es conflicto.
3. El repositorio bloquea el intento y el motor exige la revisión esperada. Confirma una reserva con el estado original, contexto mínimo y validación neutra, y libera SQL. El workflow analiza y recalcula desde esa base; el candidato transaccional neutro no aporta deltas acumulados al nuevo cálculo.
4. `ProspectAgent` recibe solo el contexto filtrado. El motor rechaza facts bloqueados y actos imposibles, como aceptar una reunión que no se solicitó.
5. Las reglas terminales de tiempo, cuelgue y point of no return tienen prioridad. Una reunión aceptada se clasifica como cualificada solo con problema e implicación descubiertos y pain del prospecto.
6. Tras nueva autorización, un compare-and-swap confirma de forma atómica comando, snapshot previo, dos turnos, eventos, análisis/evidencia, discoveries, estado y cierre de rama. La revisión aumenta una sola vez. Análisis y respuesta comparten un deadline fuera de SQL; un análisis inválido no genera respuesta ni confirma estado.
7. Replay lee exclusivamente lo persistido y nunca vuelve a ejecutar el proveedor. El Checkpoint 8 expone una proyección pública por REST/WebSocket y reconexión; el 9 incorpora reservas y límites apropiados para I/O externo. El turno fallido no modifica estado de negocio ni transcript; una respuesta con reserva caducada o cancelada no puede confirmarse.

## 6. Tiempo, desconexión y pausa

Duraciones selladas: 180, 300, 600 segundos o ilimitado. El Checkpoint 8 usa el reloj del servidor para aplicar el límite; el contador del navegador es una representación. Se guarda tiempo acumulado y límites para recuperar el proceso tras un reinicio.

El reloj avanza mientras se espera al SDR; una desconexión del navegador no lo congela. Con WebSocket conectado, el servidor cierra la llamada al deadline aunque no llegue otro turno. Si la conexión se pierde, el plazo se aplica al recuperar la sesión por REST o WebSocket. Desde el 9, el tiempo efectivo resta `excluded_seconds` y el intervalo de generación reservado, limitado a su caducidad. Confirmar o abandonar acumula esa exclusión una sola vez; recuperar una reserva caducada limita la exclusión al plazo reservado. El navegador representa esa pausa y sincroniza el reloj con el servidor tras confirmación o error.

Las pausas del coach y la política general de caídas técnicas llegan con sus fases. Una caída del proceso no congela indefinidamente el reloj y no se afirma recuperación global de toda interrupción. Una llamada ya vencida no consume una petición al proveedor.

El snapshot conserva tiempo restante. Rewind de formación lo restaura y mantiene por separado tiempo real total y coste de todos los intentos. Esto permite aprender sin presentar un intento asistido como equivalente a uno sin ayuda. La política temporal se versiona para que una comparación no mezcle reglas distintas.

## 7. Historial, snapshots y rewind

Cada evento lleva ID, organización, simulación, rama, secuencia de sesión, fecha UTC, tiempo activo, turno causal, tipo, versión de payload y datos necesarios para replay. Se almacenan observaciones aceptadas y resultados externos: reconstruir no vuelve a llamar a la IA.

Eventos implementados: `SimulationStarted`, `UserTurnReceived`, `ProspectTurnGenerated`, `TurnAnalyzed`, `AnalysisEvidence`, `FactUnlocked`, `FactDiscovered`, `FactVolunteered`, `StateChanged`, `ObjectionTriggered`, `ObjectionResolved`, `PointOfNoReturnReached`, `MeetingRequested`, `MeetingAccepted`, `MeetingRejected`, `SimulationEnded`, `CoachIntervened`, `CoachResumed`, `CoachModeChanged`, `RewindRequested` y `RewindApplied`. Análisis e intervención vinculan su turno causal; todos conservan secuencia global creciente. El inicio registra el modo de coach elegido, aunque no haya ninguna intervención.

El snapshot previo a cada turno captura métricas del prospecto, hechos y procedencia, elegibilidad, contadores, objeciones, pain speaker, errores, terminalidad, point of no return, tiempo activo confirmado y posiciones del transcript/eventos. Su hash valida la lectura. Semilla, hipótesis, escenario y versión de motor permanecen en la misma simulación y no se modifican al rebobinar. Un snapshot inicial permite rebobinar el primer turno.

Rewind, habilitado inicialmente desde una intervención con `CoachMode.ON`:

1. Verificar participante, organización, modo, estado pausado, snapshot objetivo y ausencia de comando en curso.
2. Registrar `RewindRequested`; conservar todos los eventos y turnos de la rama original.
3. Marcar la rama original como descartada, crear una hija con padre y snapshot de bifurcación y restaurar el estado completo.
4. Cambiar la rama activa y registrar `RewindApplied` de forma atómica. Un reintento del mismo comando no crea otra hija.
5. La nueva rama hereda el prefijo del padre hasta la secuencia del snapshot; añade su propio sufijo. No copia turnos para volver a puntuarlos.

Si el snapshot era anterior al point of no return, la nueva rama puede evitarlo; el punto de pérdida original permanece en la rama descartada y en la auditoría. Si era posterior, se hereda y sigue irreversible. Esta distinción resuelve la aparente tensión entre rewind y «el point of no return no desaparece».

Desde el 11, el transcript público y el contexto de los agentes utilizan la ruta efectiva; el replay privado conserva todas las ramas. Cada hija hereda las posiciones de turno/evento del snapshot del padre. Revisiones y secuencias globales siguen aumentando aunque el índice de conversación retroceda. Antes de bifurcar se añade un snapshot del estado completo del intento descartado, incluido su punto de pérdida. Informe, timeline y score sobre esta ruta se implementarán en el 12-13; un nuevo benchmark es una simulación distinta.

`PAUSED_COACH` congela indefinidamente el reloj de una llamada abierta hasta que el participante resuelva la intervención. Una llamada ya perdida conserva `ENDED` y su resultado con intervención pendiente; continuar no revierte su pérdida. El timeout del escenario no genera una pausa del coach. `practice_seconds` acumula segundos activos imputados a turnos SDR confirmados de todas las ramas, sin retroceder al reintentar; no representa duración de habla ni todo el tiempo de pared. `rewind_count` conserva los reintentos. El registro durable de coste/uso IA corresponde al 23; los logs existentes se conservan.

## 8. Evaluación híbrida

Se calculan de forma determinista hechos y pesos, cobertura SPIN, preguntas, tiempo, ruido, talk ratio, triggers, reunión, pérdida y point of no return. La IA aporta valoraciones semánticas acotadas y con evidencia sobre apertura, calidad de preguntas, escucha, reformulación, profundidad y objeciones. Ningún agente devuelve por sí solo la nota global.

Propuesta de extracción para discutir antes del Checkpoint 12:

```text
F = facts privados relevantes de la versión (excluir públicos y ruido)
crédito(f) = 1 si descubierto por pregunta con evidencia
             0,25 si solo ofrecido por el prospecto
             0 si no fue revelado
extracción = 100 * suma(peso(f) * crédito(f)) / suma(peso(f))
```

Se toma el mejor crédito respaldado por evidencia dentro de la ruta efectiva; nunca se suman dos créditos para el mismo fact. El coeficiente 0,25 es una propuesta de producto, versionada con la rúbrica y pendiente de calibración. El denominador usa el escenario, no solo los hechos que el participante consiguió desbloquear. Un escenario con ramas mutuamente excluyentes debe definir oportunidades puntuables compatibles; no se exige descubrir hechos imposibles entre sí.

SPIN usa el mismo principio por capa. Denominador cero significa `NOT_APPLICABLE`, no 0 ni 100. Los escenarios de evaluación integral deberán tener oportunidades puntuables en las cuatro capas. Los valores de Overall 0-100 se derivarán de una combinación versionada de métricas con pesos explícitos; los pesos se calibran en el Checkpoint 12 y no se inventan como si estuvieran validados.

Métricas visibles: Overall, Situation, Problem, Implication, Need-payoff, Opening, Question Quality, Listening, Objection Handling, Meeting Quality e Information Extraction. Además: talk ratio, tiempo de práctica, ruido, hechos disponibles/no descubiertos, procedencia, pain speaker y desenlace.

En texto, talk ratio aproxima proporción de palabras con algoritmo versionado; no se presenta como duración real. En voz se usan intervalos de habla y política de solapamiento. Si no hay habla, ratio no aplicable. Pausas del coach no cuentan como habla del SDR.

Una crítica IA requiere criterio, turno(s), offsets, cita verificable, explicación y confianza. Las citas deben existir en la transcripción efectiva; evidencias de otra rama no sirven. Si falta análisis semántico, el informe queda parcial con métricas deterministas y estado explícito; no se sustituye silenciosamente por un cero.

El post-call mostrará la hipótesis inicial frente al pain real, oportunidades perdidas con condición que faltó, SPIN, timeline, transcript anotado, evolución de interés/confianza, intervención y turno de pérdida, reunión y ramas. Estos datos solo se revelan tras finalizar y según permisos.

Recalcular crea una revisión de evaluación con nuevas versiones, no sobrescribe la anterior. Benchmarks separan versión exacta del escenario, rúbrica, motor, modo coach, modalidad y configuraciones observadas de análisis/evaluación/voz. Un resultado asistido queda identificado. La política temporal independiente y el proveedor del prospecto no están completamente registrados para llamadas antiguas; no se afirma equivalencia experimental de condiciones no persistidas.

## 9. Casos de aceptación que guiarán los tests

| Caso | Resultado esperado |
| --- | --- |
| Pregunta irrelevante con confianza alta | Fact dependiente permanece sin revelar |
| Pregunta relevante sin prerrequisito | No se revela el fact dependiente |
| Dependencia y confianza satisfechas | Fact elegible; solo revelación confirmada aporta crédito |
| Pitch temprano y pérdida de confianza | Deltas y causa verificables; puede perderse la llamada |
| LLM solicita fact bloqueado o inventado | Plan rechazado y ninguna fuga al cliente |
| Edición de empresa/persona/escenario tras publicar | Versión usada por el intento sin cambios |
| Dos pestañas envían un turno | Solo una modificación; conflicto o resultado idempotente |
| Rewind del primer turno o de rewind anterior | Snapshot íntegro, rama única, prefijo sin duplicación |
| Rewind antes/después de point of no return | Nueva oportunidad solo si el snapshot era anterior |
| Fact ofrecido frente a descubierto | Créditos distintos y evidencia conservada |
| Pain sugerido por SDR y respondido con «sí» | No equivale a verbalización autónoma del prospecto |
| Usuario cambia IDs de organización/simulación | No recibe datos ni puede modificar otra organización |
| Desconexión/reconexión y timeout | Reloj de servidor y solo mensajes confirmados |
| Redis cae después de cerrar llamada | Trabajo pendiente durable y recuperable |

## 10. Evolución prevista

Modo candidato: invitación de un solo uso, expirable, 2-3 asignaciones y acceso limitado; política de resultados y coaching fijada antes de empezar. Biblioteca: momentos sugeridos por IA requieren confirmación del manager. Generador IA: genera borrador, revisión humana, validación y publicación explícita. Voz: amplía transporte y metadatos, no reescribe el dominio.

CRM, URLs, RAG, embeddings, pgvector, gamificación, training paths, SSO/SCIM y API pública quedan fuera de las fases actuales salvo decisiones de límites. No se crearán sus tablas ni adaptadores en el Checkpoint 0.

## Evaluación efectiva — Checkpoint 12

Rúbrica v1: mayor crédito causal por fact, pregunta=1 y ofrecido=0,25, sin público/ruido/NEVER en el denominador. SPIN no aplicable usa `null`. Overall: extracción 60 %, reunión 25 % y pain 15 %; reunión cualificada=100, sin cualificar=40, resto=0; pain prospecto=100, compartido=25, SDR/ausente=0. Si extracción no aplica se normalizan los pesos restantes. Coeficientes iniciales sin calibración empírica.

Criterios semánticos: grado controlado, citas exactas, offsets, hablante, explicación y confianza. Conversión local a 25/65/100; no altera Overall ni datos objetivos. Falta de evidencia queda nula con estado explícito; el fake no evalúa semánticamente por defecto. Resultado conserva hechos/procedencia, pain speaker, reunión, oportunidades disponibles/bloqueadas, pérdida, palabras, preguntas, ruido, tiempos y condición asistida. Tiempo de ruido imputado al turno entero, sin medir duración de habla.

Ramas descartadas no aportan crédito ni citas vigentes; sus intervenciones/tiempo de práctica se separan. El motor actual no promueve un fact ofrecido a descubierto por una mención posterior. El resultado y su job fijan rama/revisión/rúbrica y son inmutables al terminar. FAILED tras tres intentos es terminal. Nueva rúbrica podrá crear otro resultado. [ADR-007](decisions/ADR-007-evaluation-rubric-and-durable-jobs.md) concreta el modelo.

## Informe post-call — Checkpoint 13

El informe es una proyección de una llamada cerrada sin coach pendiente, sobre el linaje efectivo y el resultado de evaluación del mismo destino final. Timeline: eventos con textos controlados, ordenados por secuencia y ligados al UUID del turno. Transcript: hablante, texto confirmado, tiempo activo y observaciones/citas validadas; una evidencia rechazada mantiene su condición visible. Offsets de citas se cuentan en puntos Unicode, tanto en Python como al resaltarlos en JavaScript.

El gráfico presenta interés y confianza de snapshots confirmados, con un estado por índice de turno y el inicio. Es una secuencia de estados del simulador, no una medición psicológica continua. Los hechos se enlazan con pregunta y respuesta según procedencia. Oportunidades proceden de la rúbrica ya aprobada. La comparación de hipótesis/pain muestra evidencia y autoría sin inferir automáticamente validez de la hipótesis. Coach descartado se resume mediante contadores; no se mezclan sus turnos con la rama evaluada.

## Progreso propio y asignaciones — Checkpoint 14

Un intento es una simulación persistida del participante, nunca una fila demo de métricas. El histórico incluye llamadas en curso, pendientes de coach, cerradas sin evaluación, PENDING/RUNNING/FAILED y evaluadas. Sólo una evaluación completa coherente con versión, contenido, rama y revisión final aporta score. Una proyección inconsistente se muestra INVALID sin puntuación ni agregación. Ninguna lectura solicita/reintenta evaluaciones; abrir el informe conserva el flujo del 13.

La cronología usa `started_at` e ID para desempatar. El filtro final es exclusivo en API; la UI incluye todo el último día UTC elegido. Progreso SPIN: media de scores no nulos de cada capa y primer/último valor cronológico con datos. El número de observaciones acompaña a cada media. N/A no entra como cero. Umbral de práctica orientativo de 60 para identificar extracción baja; crítica semántica sólo a partir de feedback aceptado NEEDS_WORK con evidencia. Fake no produce críticas semánticas.

Comparación inicial: primera y última evaluación de la misma versión dentro de la muestra y una serie compatible de rúbrica/asistencia/estado semántico/proveedor/modelo. Versiones o condiciones diferentes no se emparejan. El flujo planificado de benchmarking sigue en el 20; no hay ranking o comparación entre personas.

`scenario_assignments`: organización, membresía participante, versión sellada, membresía asignadora, fecha de asignación, límite opcional y cancelación opcional. FK compuestas impiden destinos de otra empresa y trigger exige sellado. Pendiente, plazo vencido, completada o escenario archivado se derivan de estos datos. Completar significa finalizar una llamada de esa versión iniciada después de la asignación, sin coach pendiente; no implica superar un score ni aprobar competencias. Repeticiones cuentan intentos reales. Asignaciones canceladas no aparecen y el filtro de histórico no modifica su estado. El enlace conserva la versión asignada aunque exista una publicación posterior.

## Analítica del equipo — Checkpoint 15

Equipo significa membresías SDR activas de la empresa actual. No incluye candidatos, managers sin rol SDR ni exmiembros. Cada agregado conserva una serie por rúbrica, asistencia y estado/proveedor/modelo semántico. Las medias se calculan sobre evaluaciones completas/coherentes del muestreo reciente; SPIN excluye null y muestra tanto intentos como personas. Los totales de práctica por SDR incluyen todo el intervalo, mientras «evaluadas en muestra» explicita el alcance global de 500.

Comparación entre personas: misma versión sellada y condiciones, al menos dos SDRs y media/count por persona, orden por nombre. La analítica por escenario mantiene versiones separadas e incluye intentos sin evaluación con N/A. Debilidad común exige evidencia NEEDS_WORK aceptada en dos o más personas; un intento con feedback duplicado cuenta una vez por criterio. Las citas permiten revisar el informe de origen. Estas medidas describen prácticas y no certifican competencias ni una diferencia causal entre personas.

Manager/admin asignan una versión publicada y activa a un SDR activo. Repetición con mismo destino/plazo es idempotente; otro plazo requiere cancelar y crear. Cancelación conserva historial, se muestra en equipo y desaparece de las asignaciones propias activas. Plazo opcional futuro hasta 365 días. Nombre del SDR filtra las asignaciones; fechas/escenario/asistencia del histórico no las alteran. Se conserva la definición de completitud del 14. El manager revisa informes finalizados y no interviene en llamadas activas ni solicita evaluaciones ajenas.

## Selección de candidatos — Checkpoint 16

`Assessment` fija empresa, destinatario por correo, caducidad y política WITHHELD/AFTER_COMPLETION. `AssessmentSlot` fija una de dos o tres versiones publicadas distintas y posición; su simulation_id sólo puede vincularse una vez. Aceptación fija la membresía Candidate y fecha, y no puede repetirse. Revocación es permanente; `now >= expires_at` equivale a expiración.

Cada prueba ejecuta el motor existente con Coach OFF y mundo sellado. Inicio repetido devuelve la llamada existente. Batería completa significa que todas sus llamadas están ENDED; no equivale a aprobar una competencia. WITHHELD no entrega informes al candidato; AFTER_COMPLETION requiere batería completa e invitación vigente. Manager mantiene evidencia, solicita jobs duraderos y compara únicamente resultados coherentes en la misma cohorte. Candidate está excluido de las agregaciones de SDR del 14-15.

## Borrador generado — Checkpoint 17

`GenerationMetadata` conserva proveedor/modelo efectivos, versión/hash del prompt, uno a cinco supuestos y dos a cuatro desenlaces distintos del motor existente. Debe incluir `QUALIFIED_MEETING_BOOKED` y `LOST`; sus explicaciones son guías de revisión de la propuesta inicial, no nuevas reglas ni promesas sobre el resultado de una llamada. El texto original de la petición no se persiste. Guardar conserva la procedencia y publicar no la incluye en la versión sellada.

El perfil generado exige que cada capa SPIN aporte entre 10 % y 40 % del peso privado puntuable, al menos una objeción, nombre de persona coincidente con briefing, hechos puntuables distintos y ausencia de su copia literal en el texto público comprobado. La validación existente sigue verificando referencias, grafo acíclico, política factual y límites de objeciones/dificultad. Un cálculo de punto fijo añade alcanzabilidad de hechos y resolución de objeciones, incluyendo ciclos fact-condición/objeción y contradicciones de intervalos dentro de una condición. Más de 64 alternativas requiere simplificar el caso para poder validarlo.

La comprobación es conservadora: presupone preguntas relevantes posibles y estados alcanzables dentro de 0-100; no demuestra la viabilidad de una secuencia real completa ni detecta paráfrasis de un hecho secreto. No certifica verdad o coherencia comercial del lenguaje natural. Manager revisa y edita antes de guardar/confirmar/publicar. Revisión esperada, validación del servidor e inmutabilidad de versiones se conservan; el motor determinista decide los desenlaces reales.

## Vigencia de credenciales — Checkpoint 22

`VerifiedIdentity` incluye `expires_at` UTC, derivado del JWT verificado y no persistido como una entidad de negocio. El vencimiento impide otra transacción o mensaje de una conexión larga; no cambia la vigencia de membresías ni sustituye las comprobaciones de sesión/permisos en SQL.

## Metadatos operativos — Checkpoint 23

Un intento de IA es una observación de transporte/port, con identidad propia y referencias tenant, no un turno confirmado ni una nota. Su estado no prueba calidad semántica. Coste/tokens desconocidos permanecen nulos; las medidas no alteran eventos, replay, rúbrica o autorizaciones. El worker diferencia operación completada, descartada por lease, duplicada, reintento o fallo; esa proyección no cambia el resultado durable de evaluación. La cola es best-effort y se declara su cobertura, sin confundirla con contabilidad financiera.
