# Checkpoint 9 — LLM Provider

Fecha de cierre técnico: 2026-10-03. Validación manual completada y checkpoint aprobado por Xavier el 2026-10-03; confirmado en `b34b927` (`feat(ai): integrate provider-agnostic prospect agent`). El Checkpoint 8 está confirmado en `324a776`. El análisis posterior se documenta en [Checkpoint 10](CHECKPOINT-10.md); este documento conserva el alcance y verificaciones del 9. La aprobación no añade evidencia de un smoke real a las verificaciones técnicas registradas.

## Alcance entregado

- `LLMPort` con petición/resultado tipados, prompt versionado, esquema de salida, presupuesto y referencias de operación.
- `OpenAICompatibleLLMAdapter` mediante HTTPX: endpoint/modelo configurables, credencial privada opcional, JSON Schema estricto, verificación sintética de capacidad y errores seguros.
- `FakeStructuredLLMAdapter` con el mismo contrato, determinista y sin red. Se conserva el fake anterior para el analizador básico y pruebas del motor.
- Timeout total, límites de entrada/salida, concurrencia acotada y reintentos únicamente ante fallos transitorios.
- `LLMProspectAgent` conectado al turno interactivo: el modelo elige un plan; el servidor valida actos y hechos y compone texto desde contenido sellado.
- Logs JSON con proveedor/modelo, prompt/version/hash, referencias, intento, estado, latencia, tokens y coste cuando el proveedor lo comunica.
- Reserva durable de turno, generación fuera de transacciones SQL y autorización nueva antes de confirmar.
- Reloj que excluye la espera de generación, recuperación de reserva caducada y protección ante respuestas tardías.
- Aviso visible de respuestas simuladas en modo fake y sincronización de turno pendiente tras reconectar.
- Smoke sintético separado y opt-in. Las suites fuerzan fake o transporte HTTP simulado; no requieren claves ni hacen llamadas LLM reales.

## Contratos y decisiones

El dominio conserva `ProspectAgent` y `SimulationEngine` sin dependencia de HTTPX o proveedores. `LLMProspectAgent` pertenece a aplicación y usa `LLMPort`; los adaptadores pertenecen a infraestructura y `AIProviders` los compone en bootstrap. La evidencia de Clean Architecture y SOLID está en [ARCHITECTURE](../ARCHITECTURE.md#aplicación-de-clean-architecture-y-solid-en-el-checkpoint-9).

`ProspectReplyPlan` permite acto, enlace conversacional de catálogo y hasta tres facts con variante `0`. Esa variante es la descripción sellada disponible hoy. No acepta texto libre, claves desconocidas, duplicadas, variantes inexistentes ni actos de reunión no solicitada. Los hechos públicos se presentan como información pública atribuida. La aplicación nunca serializa el escenario completo ni las claves de facts todavía ocultos del estado. El contexto limita los candidatos a doce facts disponibles y la conversación a doce mensajes previos más el turno actual, priorizando hechos privados nuevos.

Este diseño protege el mundo sellado, con naturalidad limitada a las descripciones y frases actuales. El analizador sigue siendo determinista básico: el análisis semántico con evidencia es el Checkpoint 10. Una respuesta inválida produce error y no altera el transcript ni la revisión de negocio.

La orquestación del 7-8 se amplía porque una generación externa no debe mantener bloqueos SQL:

```mermaid
sequenceDiagram
    participant WS as WebSocket
    participant FLOW as SimulationTurnWorkflow
    participant DB as PostgreSQL
    participant AI as ProspectAgent / LLMPort
    WS->>FLOW: Comando UUID, revisión y texto
    FLOW->>DB: Autorizar, preparar y reservar
    DB-->>FLOW: Commit de reserva y liberar conexión
    FLOW->>AI: Contexto filtrado con timeout
    AI-->>FLOW: Plan validado
    FLOW->>DB: Nueva autorización, reserva y revisión
    DB-->>FLOW: Commit atómico de turno y exclusión temporal
    FLOW-->>WS: Estado público confirmado
```

La reserva usa un UUID propio y dura el timeout más cinco segundos. Confirmar, abandonar o cerrar la libera y acumula el tiempo excluido una sola vez. Si el proceso cae, otra conexión recupera la reserva después de su caducidad; la exclusión se limita a ese intervalo. Una revocación de Auth durante generación impide confirmar y deja la reserva acotada, sin omitir autorización para limpiarla. Cerrar manualmente también impide que una respuesta tardía reactive la llamada. Un comando completado idéntico devuelve su recibo sin generar otra respuesta.

El WebSocket añade `sync`; `ready/session` incluyen `provider_mode`, `excluded_seconds`, `clock_paused_at` y `clock_pause_until`. No publican UUID interno de reserva, configuración, persona privada, facts ocultos ni plan. La reconexión sincroniza una generación pendiente antes de considerar reenviar el comando. El navegador no congela el tiempo de espera del SDR al perder conexión.

## Configuración y operación local

El stack sigue arrancando sin configuración de IA:

```powershell
npm run dev:infra
npm run seed:local
npm run dev
```

El primer comando aplica la revisión Alembic `f6067cee7586`. Abre [Pein local](http://127.0.0.1:5173) y utiliza las cuentas de `.cache/demo-accounts.json`, ignoradas por Git. README mantiene las instrucciones de registro y administración; la guía completa de instalación/uso/admin sigue en el Checkpoint 25.

| Variable backend | Valor predeterminado / restricción |
| --- | --- |
| `PEIN_LLM_PROVIDER` | `fake`; `compatible` exige URL y modelo explícitos |
| `PEIN_LLM_BASE_URL` | Sin valor; raíz de API, sin `/chat/completions`; HTTPS o HTTP de loopback |
| `PEIN_LLM_MODEL` | Sin valor; identificador del modelo servido |
| `PEIN_LLM_API_KEY` | Sin valor; opcional para servidores locales, solo entorno privado backend |
| `PEIN_LLM_TIMEOUT_SECONDS` | 15; entre 1 y 60; incluye cola, probe, generación y backoff |
| `PEIN_LLM_MAX_RETRIES` | 1; entre 0 y 2 reintentos por petición |
| `PEIN_LLM_CONCURRENCY` | 4; entre 1 y 32 peticiones por proceso |
| `PEIN_LLM_MAX_OUTPUT_TOKENS` | 500; entre 100 y 2.000 |
| `PEIN_LLM_TOKEN_PARAMETER` | `max_tokens`; admite `max_completion_tokens` |

Para un endpoint ya disponible, edita el `.env` ignorado o proporciona variables al proceso backend; no sobrescribas un `.env` existente. Un servidor vLLM local puede usar `http://127.0.0.1:8080/v1` y el nombre exacto de su modelo. Reinicia la API después de cambiar configuración. No cambiar proveedor durante llamadas abiertas: actualmente se selecciona por proceso, no queda fijado por simulación. No se ha instalado ni desplegado ningún servidor de modelos.

Antes de enviar contexto privado, la primera petición por proceso hace un probe sintético de salida estructurada. El transporte exige una respuesta JSON válida y el agente comprueba esquema y significado. No hay fallback silencioso al fake. `/ready` comprueba la infraestructura de la aplicación; no certifica las capacidades del proveedor, que se validan bajo demanda. Referencias: [Structured Outputs](https://developers.openai.com/api/docs/guides/structured-outputs), [vLLM](https://docs.vllm.ai/en/stable/examples/features/structured_outputs/) y [timeouts HTTPX](https://www.python-httpx.org/advanced/timeouts/).

El transporte acepta hasta 60.000 caracteres de entrada y 128 KiB de respuesta HTTP. Reintenta 408, 429, 500, 502, 503, 504 y fallos transitorios de red, con backoff y jitter dentro del deadline. Autenticación, configuración incompatible, refusal, truncado, JSON inválido o plan inválido fallan sin reintento automático. Una llamada ya vencida no consume una petición al proveedor.

El smoke con consumo explícito usa solo conversación sintética, sin datos de usuarios:

```powershell
npm run llm:smoke -- --allow-provider-call
```

Requiere modo compatible, URL y modelo. Sin `--allow-provider-call`, el comando se rechaza antes de ejecutar cualquier petición. Puede hacer un probe y una generación, con sus reintentos configurados. No se ha ejecutado contra un proveedor real en esta fase.

## Persistencia y seguridad

La migración incorpora `simulation_turn_leases` y `simulations.excluded_seconds`. La reserva contiene hash/revisión/fechas, sin transcript; tiene una sola fila por intento, FK tenant y RLS activada y forzada. El runtime solo recibe `SELECT`, `INSERT` y `DELETE`; los roles de Data API no tienen privilegios. Se mantiene el aislamiento de participante de las tablas padre. [RLS de Supabase](https://supabase.com/docs/guides/database/postgres/row-level-security/) describe la base de estas políticas.

También corrige la comprobación diferida de rama activa para consultar la fila final al commit. La acumulación de tiempo y el cierre dentro de una transacción producen varias actualizaciones; evaluar la primera copia de `NEW` contra una rama ya cerrada rechazaba un cierre válido. La corrección conserva la invariante, RLS y los permisos del invocador. No se ha cambiado una migración anterior.

Las credenciales no se exponen al navegador, ni se incluyen en Git o logs. Se rechazan URL con credenciales/query/fragmento, se deshabilitan redirecciones y proxies de entorno y se sanitizan los errores. Cada intento registra uso disponible; ausente permanece desconocido. La cancelación del transporte y el deadline no se registran como éxito.

El transcript renderizado, eventos, discoveries y snapshots permiten replay sin llamar al modelo. No se conserva un registro separado del plan JSON ni una tabla `ai_runs`: los metadatos actuales se emiten a logs. Su almacenamiento consultable, retención y agregación de consumo por organización quedan explícitos en el Checkpoint 23. No hay presupuesto global por tenant ni garantía de evitar una segunda factura si el proveedor procesó una petición cuyo resultado se perdió.

## Verificaciones ejecutadas

| Comando / revisión | Resultado |
| --- | --- |
| `npm run check` | PASS: Ruff/ESLint/formato, mypy de 140 archivos, TypeScript, 139 tests backend ordinarios, 13 frontend y build PWA con 26 recursos precacheados |
| `npm run test:integration` | PASS: 25 casos reales de PostgreSQL/Supabase Auth/Redis/Storage |
| `npm run test:e2e` | PASS: 20 flujos, 10 escritorio y 10 Pixel 7 emulado |
| Capturas del flujo de llamada | PASS: 2 recorridos adicionales; escritorio 1365×900 y Pixel 7; sin errores de consola |
| `npm run db:migrate` / `npm run db:check` | PASS: revisión nueva aplicada; sin diferencias de metadata pendientes |
| `npm run llm:smoke` sin opción | PASS de la guarda: salida 2, sin llamada al proveedor |
| Proveedor real | No ejecutado; compatibilidad/calidad de un endpoint concreto pendientes de smoke y revisión |

Los 23 tests del proveedor cubren transporte simulado, probe único, timeout total, retries, límites de concurrencia, logs seguros, uso/coste y planes inválidos. Seis tests del workflow verifican fase transaccional, fallos, recuperación, respuesta tardía, cierre y llamada vencida. La integración observa una reserva desde otra conexión durante generación, comprueba ausencia de `idle in transaction` runtime, aislamiento RLS y revocación de Auth antes de confirmar. El fallo no incrementa revisión ni guarda turnos; un comando confirmado repetido no vuelve a generar.

La suite de pytest fuerza fake para evitar heredar configuración privada. Playwright fuerza fake y exige arrancar su propia API; si el puerto 8000 está ocupado, falla antes de reutilizar un servidor que podría tener IA real. Detén `dev` o `dev:backend` antes de E2E. El servidor Vite puede reutilizarse. El navegador integrado de Codex falló al iniciar su kernel (`MODULE_NOT_FOUND`); la revisión visual se hizo mediante la suite Playwright existente y capturas externas al repositorio, inspeccionadas en escritorio y móvil. No hubo defectos visibles en aviso, cabecera, transcript o entrada.

`infra:verify` pasó en el Checkpoint 8; no se repitió la recreación de contenedores en esta fase. No se ha validado una instalación limpia ni un dispositivo físico; corresponden a los checkpoints previstos.

## Inventario exacto de archivos

Creación:

- `backend/app/ai/__init__.py`, `application/__init__.py`, `application/contracts.py`, `infrastructure/__init__.py`, `infrastructure/compatible.py`, `infrastructure/fake.py`.
- `backend/app/bootstrap/ai.py`, `llm_smoke.py`.
- `backend/app/simulations/application/prospect.py`, `turn_workflow.py`.
- `backend/migrations/versions/f6067cee7586_add_interactive_provider_turn_leases.py`.
- `backend/tests/test_llm_provider.py`, `test_simulation_turn_workflow.py`.
- `docs/checkpoints/CHECKPOINT-9.md`.

Modificación:

- `.env.example`, `README.md`, `package.json`, `scripts/tasks.mjs`.
- `backend/app/bootstrap/application.py`, `authentication.py`, `logging.py`, `settings.py`.
- `backend/app/shared/http/session.py`.
- `backend/app/simulations/api/routes.py`, `schemas.py`; `application/ports.py`, `service.py`; `domain/engine.py`, `models.py`; `infrastructure/repository.py`, `serialization.py`, `tables.py`.
- `backend/tests/conftest.py`, `test_local_infrastructure.py`, `test_settings.py`, `test_simulation_application.py`, `test_simulation_integration.py`.
- `frontend/playwright.config.ts`, `frontend/e2e/text-simulation.spec.ts`.
- `frontend/src/features/simulations/SimulationPage.tsx`, `realtime.ts`; `frontend/src/shared/api/schema.d.ts`, `frontend/src/shared/styles/base.css`.
- `docs/AI_ARCHITECTURE.md`, `ARCHITECTURE.md`, `DATABASE.md`, `DOMAIN.md`, `PROGRESS.md`, `ROADMAP.md`, `SECURITY.md`, `checkpoints/CHECKPOINT-8.md`.

No se añadieron dependencias ni se modificaron lockfiles. Capturas, datos de prueba y credenciales locales permanecen fuera de Git.

## Validación manual

1. Ejecutar los comandos de arranque anteriores. Entrar con cuenta de práctica, publicar un escenario y abrir **Entrenamiento → Preparar llamada**. Iniciar con una hipótesis de dolor.
2. Confirmar **Modo de prueba · Respuestas simuladas**, conexión y reloj. Enviar una pregunta y comprobar exactamente un turno propio y una respuesta, ambos conservados al volver a abrir la llamada.
3. Probar cierre y presentación móvil: botones, transcript y entrada accesibles, sin desbordamiento horizontal. El reloj debe avanzar al esperar al SDR. La espera del fake es inmediata; los tests con proveedor lento verifican la exclusión temporal.
4. Revisar las respuestas controladas y aceptar o señalar el compromiso de naturalidad. El fake no acredita calidad conversacional de un modelo real ni análisis semántico.
5. Opcional, con un proveedor elegido y autorizado: configurarlo de forma privada, reiniciar API y ejecutar el smoke opt-in. Después practicar una llamada nueva; revisar actos/selección de facts, espera del reloj y ausencia del aviso fake. Las preguntas sobre facts bloqueados no deben revelar esos hechos. No cambiar configuración de llamadas abiertas.
6. En un entorno local de prueba compatible, un endpoint inaccesible debe mostrar un error seguro y permitir reintentar el texto sin añadir turnos confirmados. Las pruebas automatizadas cubren incompatibilidad, plan inválido, revocación y respuesta tardía.
7. Volver a `fake` y reiniciar si se utilizó compatible. Registrar por separado aprobación del flujo fake y resultado del proveedor real; no dar el smoke por ejecutado si no se configuró un endpoint.

Comandos técnicos, con infraestructura activa y sin otra API en el puerto 8000 para E2E:

```powershell
npm run check
npm run db:check
npm run test:integration
npm run test:e2e
```

## Límites y siguiente paso

El proveedor y sus capacidades se verifican mediante transporte simulado, sin acreditar un endpoint/modelo real. Las frases son controladas y solo hay una variante factual. El análisis semántico es el 10; coach/rewind el 11; evaluación/informe el 12-13. Quedan ticket WebSocket de un solo uso y límites de conexión para el 22, y observabilidad durable para el 23. Una desconexión sin conexión abierta materializa el vencimiento al recuperar; no existe job global de cierre. La sesión Auth sigue en memoria.

Xavier ha autorizado el commit y el inicio del siguiente checkpoint. Mensaje:

```text
feat(ai): integrate provider-agnostic prospect agent
```

Checkpoint 9 aprobado tras validación manual el 2026-10-03.
