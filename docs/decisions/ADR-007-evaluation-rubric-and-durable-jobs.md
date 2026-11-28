# ADR-007 — Rúbrica inicial y evaluación durable

Estado: implementado en Checkpoint 12; pendiente de validación manual. Fecha: 2026-10-08.

## Decisión de scoring

La rúbrica v1 puntúa el escenario sellado y el linaje efectivo. Cada hecho privado puntuable aporta su peso: crédito 1 para `DISCOVERED_BY_QUESTION`, 0,25 para `VOLUNTEERED_BY_PROSPECT`. Se selecciona el mayor crédito causal confirmado una sola vez. Hechos públicos, ruido y `NEVER_DURING_CALL` quedan fuera del denominador; estar bloqueado no elimina un hecho descubrible del denominador. SPIN aplica la misma fórmula por capa; denominador cero produce `null`.

Overall = extracción ponderada × 0,60 + calidad de reunión × 0,25 + pain × 0,15. Reunión cualificada: 100; reunión confirmada sin cualificar: 40; ausencia de reunión o pérdida: 0. Pain del prospecto: 100; compartido/ambiguo: 25; SDR o ausente: 0. Si extracción no aplica, se normalizan los otros dos pesos. El Overall conserva decimales, limitado a 0-100. No suma ni resta triggers del coach: se registran junto a la condición asistida y los reintentos.

Los pesos son una política de producto inicial, sin calibración empírica ni afirmación de validez predictiva. El motor actual no vuelve a registrar un fact ya conocido; no transforma un hecho ofrecido en descubierto por una mera mención posterior. El reductor sí conserva el mayor crédito si hay varias evidencias válidas. No se añade esa promoción de conocimiento silenciosamente.

El talk ratio usa palabras Unicode, incluyendo citas y excluyendo tags de control; no mide tiempo hablado. Tiempo activo total, tiempo confirmado en turnos y práctica acumulada se publican separados. El tiempo imputado a preguntas sobre ruido es una aproximación por turno completo, también cuando ese turno mezcla varios temas.

Una oportunidad perdida diferencia disponibilidad histórica (`FactUnlocked` efectivo) de condiciones pendientes al cierre. Describe pesos, prerequisitos/condiciones y un enfoque abierto por capa. No promete que ese enfoque desbloquee un dato: las condiciones del escenario siguen aplicándose.

## Decisión semántica

Un prompt independiente (`post_call_evaluation` v1) propone un grado por criterio, con confianza, explicación y hasta dos citas exactas de turnos efectivos. Necesita evidencia del SDR; escucha/reformulación requieren prospecto seguido por respuesta SDR. Confianza inferior a 80 o pareja ausente se conserva como evidencia rechazada, sin score. Citas falsas, fuera de rama, duplicados de criterio o esquema inválido fallan el intento. Grados locales: NEEDS_WORK=25, ADEQUATE=65, STRONG=100. No alteran Overall, SPIN, procedencia, pain speaker ni desenlace.

El prompt recibe únicamente transcript efectivo e hipótesis, sin descripciones privadas no reveladas, reglas, pesos o herramientas. Citas verificadas garantizan su existencia, no la corrección universal de la interpretación o explicación. No hay una evaluación de precisión con modelos reales. Con fake sin guion, `FAKE_NOT_ASSESSED` y dimensiones semánticas nulas. Sin transcript: `NO_TRANSCRIPT`; más de 100 turnos o 55.000 caracteres de payload: `SKIPPED_INPUT_LIMIT`, sin truncar silenciosamente. Se preserva nombre/versión/hash del prompt, modelo/proveedor y hash SHA-256 de fuentes objetivas. Logs conservan la trazabilidad anterior; `ai_runs` llega en el 23.

## Decisión de durabilidad

`evaluation_jobs` sirve como solicitud durable y resultado inmutable. La clave única es organización, simulación, rama final, revisión final y rúbrica. Solo se solicita tras `ENDED` sin coach pendiente; antes podría haber rewind. POST es idempotente por recurso y el informe del 13 podrá solicitarlo al abrirse. No hay `BackgroundTasks`, llamada LLM dentro de HTTP ni dependencia de Redis para confirmar la solicitud.

El worker existente Dramatiq/Redis escanea hasta 200 trabajos cada cinco segundos. Los mensajes contienen solo UUID. Cada ejecución adquiere una reserva SQL de 90 segundos bajo bloqueo, confirma la transacción, carga fuentes con otra transacción breve, evalúa fuera de SQL y confirma únicamente si conserva su token y reserva válida. Presupuesto semántico máximo 60 segundos; actor 120 segundos. Tres intentos como máximo, incluidas recuperaciones de crash; backoff 10/20 segundos tras los primeros fallos. Una entrega duplicada con reserva viva o resultado terminado no vuelve a evaluar. Caídas antes/después del envío y reservas huérfanas se recuperan por el scanner; Redis no es el registro de autoridad.

Las entregas al menos una vez no garantizan una sola factura externa: un proceso puede perder una respuesta ya cobrada. Un resultado único evita duplicar el informe. Backlog grande y múltiples procesos pueden producir mensajes duplicados; límites globales, métricas, calibración y rendimiento quedan para el 23. FAILED es terminal tras agotar intentos; POST repetido lo consulta, no borra su auditoría. No hay aún acción de reproceso administrativo ni nueva rúbrica desplegada.

El rol `pein_worker` no tiene BYPASSRLS, acceso a Auth, escrituras de simulación ni DELETE. Puede leer metadatos globales de trabajos, pero no resultados; las fuentes de negocio requieren job/token vigentes en contexto de transacción. Solo modifica columnas de ejecución/resultado de jobs abiertos. Runtime solicita y lee sus llamadas, sin escribir scores o estados. La revisión incremental `e43f1fc6dbb6` restringe la lectura inicial del worker a columnas de metadatos; no reescribe la migración aplicada. Migraciones y RLS se verifican con PostgreSQL real.

Referencia técnica: [Dramatiq y actores idempotentes](https://dramatiq.io/guide.html), [RLS y privilegios de Supabase](https://supabase.com/docs/guides/database/postgres/row-level-security). Se mantuvo Alembic por la convención ya autorizada del repositorio.
