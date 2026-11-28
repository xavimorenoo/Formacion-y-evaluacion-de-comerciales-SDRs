# ADR-011 — Generación asistida de escenarios

Fecha: 2026-10-10. Estado: implementada, validada manualmente y aprobada por Xavier junto al Checkpoint 17 el 2026-10-12.

## Contexto

El manager necesita transformar una descripción en un borrador completo revisable, manteniendo el editor del 6, el mundo sellado y las reglas del motor del 7. Una propuesta probabilística puede introducir dependencias imposibles, información privada en el brief o supuestos comerciales inconsistentes. El proveedor puede tardar y los permisos pueden cambiar mientras responde.

## Decisión

`ScenarioGenerationWorkflow` depende de `ScenarioGenerationPort` y de contextos transaccionales. Autoriza `scenario.manage`, sale de SQL y llama al proveedor con deadline global de 45 segundos. Al terminar abre otra transacción, reautoriza, bloquea organización, vuelve a autorizar y utiliza `ScenarioBuilder.create_generated`. Escenario DRAFT, borrador revisión 1 y auditoría se insertan atómicamente. No hay publicación en este flujo. Revocar durante la espera o fallar el proveedor impide almacenar.

`LLMScenarioGenerator` reutiliza el `LLMPort` compartido con prompt `scenario_generation` versión 1/hash, entrada de 20-3000 caracteres y dificultad EASY/MEDIUM/HARD. La petición requiere salida JSON Schema estricta, con campos obligatorios y sin adicionales, y 4000 tokens de salida. El transporte admite hasta 6000 sólo para esta operación. Los presupuestos de prospecto/análisis/evaluación se conservan. La descripción es dato de usuario no confiable y no habilita herramientas, URLs, SQL, IDs o publicación. UUIDs, dependencias, política factual, condiciones y preset se compilan en servidor.

La salida inicial propone 4-16 hechos privados, todas las capas SPIN, una a cuatro objeciones dentro de los límites del preset, explicaciones de desenlaces del motor y supuestos para revisar. Pydantic estricto valida forma/tipos; las invariantes existentes validan referencias/grafo y el perfil generado añade balance de peso SPIN 10-40 % por capa, hechos distintos, nombre de persona consistente y ausencia de copia literal de hechos puntuables en el texto público comprobado. Un punto fijo detecta hechos y resoluciones inalcanzables, ciclos de condiciones y contradicciones de intervalos. La expansión de condiciones se limita a 64 alternativas y exige simplificar si se supera.

`GenerationMetadata` sólo existe en el borrador privado: proveedor/modelo, versión/hash, supuestos y dos a cuatro desenlaces distintos, incluyendo reunión cualificada y pérdida. Son notas de la propuesta inicial, no nuevas condiciones ejecutables del motor. No se persiste la petición original ni se cambia `ScenarioVersion`, su esquema o hash. Guardar conserva metadatos y SQL runtime no tiene UPDATE de esa columna. El cliente tampoco puede enviarla en el DTO editable. Se reutiliza la RLS privada existente; no se amplían grants públicos/worker ni se crean tablas.

El builder muestra supuestos/desenlaces y requiere guardar, revisar y marcar confirmación antes de publicar. Cualquier edición o nueva revisión invalida la confirmación local. La API exige `reviewed_generation=true`, revisión esperada y validación completa. Guardar permite preservar una edición inválida mostrando sus incidencias; publicar la rechaza. El manager tiene la responsabilidad de revisar contenido comercial y confidencialidad. No se puede demostrar esa lectura humana mediante un booleano; se registra la acción explícita y se conservan controles técnicos.

El fake devuelve un ejemplo ficticio fijo y aplica el preset elegido; la UI identifica esta limitación. No imita adaptación semántica a la descripción. Un proveedor compatible usa la configuración ya existente; salida inválida/incompatible falla de forma segura sin fallback automático. Tests ordinarios no consumen una API real.

## Consecuencias y límites

SRP separa orquestación, compilación, validación, repositorio y UI; ISP introduce un port específico; DIP mantiene frameworks fuera de dominio/aplicación. Bootstrap compone el adaptador. La publicación/editor/motor previos se reutilizan sin crear una segunda ruta de sellado. Los tests incluyen proveedor fuera de transacción, revocación, fallos, tenant/roles y regresión del editor manual.

La alcanzabilidad es conservadora y local: supone preguntas relevantes posibles y métricas dentro de 0-100; no prueba que exista una secuencia conversacional completa realizable. La detección de copia literal no cubre paráfrasis ni toda incoherencia de lenguaje natural. Desenlaces previstos no prometen un resultado real y la calidad de un modelo real no está certificada por el fake o MockTransport.

Generación síncrona acotada, sin jobs/streaming/cancelación remota o idempotencia de peticiones. El deadline cancela la espera local; no garantiza que un proveedor deje de procesar ni evita una segunda llamada explícita tras un resultado de red perdido. La transacción asegura que no quede un borrador parcial. El perfil generado se conserva tras editar y requiere cumplir su balance para publicar. Si se desea calibrar/relajar esta política debe hacerse de forma explícita en una fase posterior.

Se mantienen treinta tablas privadas, RLS forzada y una migración nullable compatible con borradores anteriores. Referencias contrastadas: [RLS de Supabase](https://supabase.com/docs/guides/database/postgres/row-level-security) y [salidas estructuradas de vLLM](https://docs.vllm.ai/en/stable/features/structured_outputs/). `ai_runs` y performance a escala siguen en el 23; voz en el 18; guía completa de instalación/uso/admin en el 25.
