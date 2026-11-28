# Checkpoint 18 — Voice MVP

Entrega: 2026-10-15. Desarrollo/pruebas iniciales: 2026-10-12; regresión final: 2026-10-15. Estado: validado manualmente y aprobado por Xavier el 2026-10-15 para cierre y commit. Checkpoints 0-17 aprobados; el 17 quedó confirmado en `ec5aab4`. Esta entrega corresponde sólo al 18. Xavier eligió API compatible configurable para STT/TTS.

## Alcance entregado

Llamada → **Activar voz** → permiso de micrófono → grabar/silenciar/reactivar → detener → transcripción revisable/editable → **Enviar** → turno confirmado → TTS del prospecto. Cancelar o **Continuar por texto** conserva la ruta de texto y libera el micrófono. Estados, nivel, conexión, espera y errores accesibles. Esperar al proveedor pausa el reloj de práctica; grabar y revisar sí consumen tiempo.

Ports STT/TTS independientes, adaptadores fake y HTTP compatible, límites y timeout. Audio de entrada por bloques; STT obtiene el contenedor completo al finalizar. TTS valida WAV completo y lo transmite acotado al navegador. Sin transcripción parcial, full duplex o interrupción del prospecto. Fake explícito: transcripción fija y tono de 250 ms, sin pretender voz real.

Metadatos privados: speaker, transcript/texto, IDs/revisión, tipo, bytes contados, duración, confianza opcional y latencia. Sin audio en DB, disco, Storage o caché PWA. Vinculación al comando idempotente al confirmar. Informe propio con duración sólo cuando cubre todos los turnos efectivos; parcial mantiene palabras. Manager/hiring no amplían acceso a estos metadatos.

## Decisiones y arquitectura

- Dominio/aplicación sin frameworks; ports pequeños para proveedor, acceso y persistencia. Bootstrap inyecta fake/compatible. Captura y transporte del navegador separados mediante interfaces. Sin dependencias nuevas.
- Motor, comandos, ramas, coaching y scoring existentes. STT no avanza el motor; TTS sólo recibe texto confirmado de PROSPECT. Port específico valida/vincula captura en la transacción de confirmación habitual; replay idéntico no duplica.
- Proveedor fuera de SQL. Lease existente hasta 30 segundos para reloj; deadline global 25 segundos, timeout HTTP 20 por defecto, sin reintentos automáticos. Desconexión cancela/libera localmente; revocación permite recuperación por TTL sin acceso privilegiado.
- Nueva transacción y reautorización tras proveedor, bloqueo de organización y revalidación de rama/revisión. Origin y JWT en WS, sin token en URL. Candidate sólo en su intento vigente; manager no pide audio ajeno.
- Migración `374546a75919` desde `81c6a440e917`, 31 tablas en el esquema: 28 con RLS forzada y tres catálogos RBAC estáticos de sólo lectura para runtime. FK compuestas, metadatos/vínculo inmutables y UPDATE runtime sólo de `command_id`. Sin grants públicos/worker nuevos.
- Proyección en informe propio sin cambiar `EvaluationResult`, rúbrica, hashes, Overall o benchmark. Excluye capturas sin enviar/ramas descartadas. Grabación incluye silencios y excluye mute; salida usa primera síntesis. No mide habla activa ni escucha real; fake se identifica.

[ADR-012](../decisions/ADR-012-provider-agnostic-voice.md) recoge contratos, fundamentos y límites. Guía completa de instalación/uso/admin en el 25; README mantiene arranque local/configuración.

## Verificación automatizada

| Comprobación | Resultado |
| --- | --- |
| `npm run check` | PASS; lint/formato, mypy 268 fuentes, TypeScript, 344 backend, 47 frontend y build PWA |
| `npm run db:check` | PASS; sin drift, head `374546a75919` |
| `npm run api:types` | PASS; contrato TypeScript regenerado |
| `npm run test:integration` | PASS; 65/65 en 402,14 s |
| E2E voz escritorio/móvil | PASS; 6/6 en 2,7 min en recheck final |
| Regresión E2E texto/hiring/editor/generador/shell-PWA | PASS; 12/12 incluidos en ejecución conjunta inicial |
| `git diff --check` | PASS |

Pruebas nuevas: 30 unidades backend de voz, cinco de estadísticas, cinco de integración, siete frontend de captura y tres recorridos de voz por viewport. HTTPX MockTransport valida multipart/JSON/WAV sin red. Harness ASGI verifica rutas reales sin añadir dependencias. Integración comprueba confirmación atómica/idempotencia, metadatos/RLS/grants, mensajes malformados, Origin/JWT, límites, revocación, desconexión y candidato. Test del reloj demuestra que cinco segundos de proveedor no consumen práctica. Estadísticas cubren cobertura completa/parcial, descartados, ausencia de datos y fake.

Incidencias resueltas: IDs bytes gigantes de pytest excedían el límite de entorno Windows; ahora tienen nombres cortos. Se ejercita ASGI directamente para evitar nueva dependencia/deprecación de TestClient. Selectores E2E acotados y tipos opcionales corregidos. El 15 Docker devolvió EOF durante verificación de persistencia y los servicios aparecieron reiniciados: `dev:infra` recuperó el stack y se limpiaron los datos exclusivos del token temporal. Se descarta la ejecución incompleta de integración y se repite con el stack disponible.

La ejecución E2E conjunta inicial pasó 17/18 en 4,7 min. El último caso móvil agotó la espera de cinco segundos de la prueba mientras STT seguía pendiente; otras peticiones locales de esa ejecución tardaron entre uno y tres segundos. Se alineó la espera del test a 35 segundos para admitir el presupuesto de proveedor de 25 segundos y la autorización/persistencia; no se cambió el comportamiento de aplicación ni se introdujeron sleeps/reintentos. Los seis casos de voz pasaron después, incluidos ambos informes. Dieciocho recorridos distintos verificados entre ambas ejecuciones. La latencia local no constituye una medición de performance de producción; no se afirma una causa más específica.

Build PWA final: 47 recursos / 855,71 KiB, panel de voz diferido. Recheck de lint, formato, TypeScript y build tras el ajuste final de limpieza: PASS. Sin caché de API/audio privados. Sin llamadas a STT/TTS/LLM reales.

## QA del frontend

Flujo: login → Entrenamiento → preparar/iniciar → activar voz → captura nativa por bloques → mute → detener → revisar/editar → enviar → dos turnos confirmados → reproducción nativa → cancelar otra captura → continuar por texto → finalizar → informe con cobertura. Otro recorrido deniega permiso y conserva texto; el tercero verifica ratio con cobertura completa.

Windows, Supabase/Auth/PostgreSQL y worker locales, fake, API `http://127.0.0.1:8000`, frontend `http://127.0.0.1:5173`; escritorio 1365×900 y Pixel 7 emulado 393×800. Browser plugin no disponible; Playwright existente. Chromium incluido rechaza `getUserMedia` con `NotSupportedError` incluso en sonda mínima; Edge instalado funciona con el mismo dispositivo sintético. Voz usa `PEIN_E2E_CHANNEL=msedge`, MediaRecorder real y reproducción nativa; sin micrófono físico ni proveedor externo.

| Comprobación renderizada | Resultado y evidencia |
| --- | --- |
| Identidad de página | PASS; URL de simulación y título Pein correctos |
| Contenido significativo | PASS; estados de llamada, transcripción, turnos e informe visibles |
| Overlay de framework | PASS; sin overlay Vite en capturas del recorrido principal |
| Consola | PASS; sin errores/warnings de aplicación en el recorrido principal de ambos viewports |
| Responsive y capturas | PASS; sin overflow horizontal global, controles accesibles con scroll del panel móvil |
| Interacción | PASS; captura, mute, edición, confirmación, reproducción, cancelación, fallback y métricas |

Doce capturas fuera de Git en `C:/Users/<usuario>/AppData/Local/Temp/pein-checkpoint18-20261015`: `checkpoint-18-{ready,recording,review,confirmed,denied,report}-{desktop,mobile}.png`. Se inspeccionaron visualmente los seis estados en ambos tamaños: avisos fake y error legibles, botones separados, texto editable, transcript con su propio scroll e informe con duración/aviso fake. El panel móvil tiene scroll independiente para alcanzar el editor y enviar; no depende de ampliar el viewport.

## Comandos para reproducir

Desde la raíz, con Docker Desktop disponible:

```powershell
npm run dev:infra
npm run dev
```

En otra terminal, si necesitas cuentas locales por rol:

```powershell
npm run seed:local
```

Credenciales sólo en `.cache/demo-accounts.json`, ignorado. Entrar en `http://127.0.0.1:5173/login`, elegir organización y preparar una llamada publicada. Mantener LLM/STT/TTS en fake para reproducir esta entrega. Configuración compatible en README/`.env.example`; no hace falta una clave para validar modo local y no existe proveedor real verificado.

Verificación técnica: detener API/frontend de desarrollo antes de E2E, que arranca sus servidores. Ejecutar integración y E2E por separado.

```powershell
npm run db:migrate
npm run db:check
npm run api:types
npm run check
npm run test:integration
$env:PEIN_E2E_CHANNEL = 'msedge'
npm run test:e2e -- voice-simulation.spec.ts text-simulation.spec.ts hiring.spec.ts scenario-builder.spec.ts scenario-generator.spec.ts shell-pwa.spec.ts
git diff --check
```

`msedge` requiere Edge instalado. En otro entorno se puede probar Chromium retirando esa variable; en este equipo su captura fallaba y el fallback a texto funcionaba. E2E fuerza fake y dispositivo sintético, sin consumir proveedor ni usar micrófono físico.

## Validación manual

- [ ] Iniciar llamada y activar voz: ejemplo fijo y tono identificados; no se presentan como reconocimiento/voz reales.
- [ ] Grabar, conceder permiso, comprobar nivel/estado, silenciar/reactivar y detener. El indicador de uso del micrófono desaparece.
- [ ] Revisar/editar transcripción sin turnos nuevos hasta **Enviar**. Enviar confirma SDR/PROSPECT una vez.
- [ ] Escuchar tono, parar y reintentar mediante **Escuchar respuesta**. Si autoplay se bloquea, usar el botón y conservar texto.
- [ ] Cancelar grabación y **Continuar por texto**; editor y envío funcionan. Denegar permiso en otra sesión muestra mensaje útil y texto disponible.
- [ ] Revisar escritorio/móvil: controles accesibles, scroll del panel y transcript legible sin desplazamiento horizontal.
- [ ] Finalizar llamada sólo con voz y abrir informe: duración y aviso fake. Mezclar texto/voz: cobertura parcial y palabras.
- [ ] Con proveedor compatible propio, comprobar reconocimiento, voz/modelo, aviso de envío, reloj durante STT/TTS y error/timeout. Requiere configuración real aparte; no forma parte de la evidencia fake.
- [ ] En micrófono físico, comprobar dispositivo/permisos, captura, mute, liberación al salir y reproducción en el navegador objetivo. Safari/iOS pendientes si son dispositivos objetivo.
- [ ] Candidate sólo usa su intento vigente; otra empresa/participante no obtiene captura, síntesis o metadatos.

## Límites conocidos

Contratos compatibles probados con transporte simulado; no certifican servidor/modelo/voz real ni su calidad/retención. Duración de captura por reloj del navegador, con silencios y sin mute; salida por primera síntesis, no escucha. Texto editado puede diferir de grabación. Sin audio almacenado, STT parcial ni conversación simultánea. Cancelación remota no garantizada; repetir TTS puede consumir otra llamada. Auth/datos privados sólo en memoria; recargar exige login. Emulación no sustituye micrófono físico, Safari/iOS o Android real. PWA de producción en el 21/25; auditoría exhaustiva en el 22 y observabilidad/performance en el 23.

## Inventario exacto

34 archivos creados y 30 modificados respecto a `ec5aab4`. No se añaden dependencias. Capturas, logs y auxiliares de QA están fuera de Git.

### Creados

- `backend/app/bootstrap/speech.py`
- `backend/app/voice/__init__.py`
- `backend/app/voice/api/__init__.py`
- `backend/app/voice/api/routes.py`
- `backend/app/voice/application/__init__.py`
- `backend/app/voice/application/ports.py`
- `backend/app/voice/application/workflow.py`
- `backend/app/voice/domain/__init__.py`
- `backend/app/voice/domain/models.py`
- `backend/app/voice/domain/timings.py`
- `backend/app/voice/infrastructure/__init__.py`
- `backend/app/voice/infrastructure/access.py`
- `backend/app/voice/infrastructure/audio.py`
- `backend/app/voice/infrastructure/compatible.py`
- `backend/app/voice/infrastructure/fake.py`
- `backend/app/voice/infrastructure/repository.py`
- `backend/app/voice/infrastructure/tables.py`
- `backend/migrations/versions/374546a75919_add_private_voice_segment_metadata.py`
- `backend/tests/asgi_socket.py`
- `backend/tests/test_voice.py`
- `backend/tests/test_voice_cancellation_integration.py`
- `backend/tests/test_voice_candidate_integration.py`
- `backend/tests/test_voice_integration.py`
- `backend/tests/test_voice_timings.py`
- `docs/checkpoints/CHECKPOINT-18.md`
- `docs/decisions/ADR-012-provider-agnostic-voice.md`
- `frontend/e2e/voice-simulation.spec.ts`
- `frontend/src/features/voice/VoicePanel.tsx`
- `frontend/src/features/voice/api.ts`
- `frontend/src/features/voice/capture.test.ts`
- `frontend/src/features/voice/capture.ts`
- `frontend/src/features/voice/microphone.ts`
- `frontend/src/features/voice/types.ts`
- `frontend/src/features/voice/voice.css`

### Modificados

- `.env.example`
- `README.md`
- `backend/app/bootstrap/application.py`
- `backend/app/bootstrap/authentication.py`
- `backend/app/bootstrap/metadata.py`
- `backend/app/bootstrap/settings.py`
- `backend/app/evaluations/api/routes.py`
- `backend/app/evaluations/domain/report.py`
- `backend/app/shared/http/session.py`
- `backend/app/simulations/api/routes.py`
- `backend/app/simulations/api/schemas.py`
- `backend/app/simulations/application/ports.py`
- `backend/app/simulations/application/service.py`
- `backend/app/simulations/application/turn_workflow.py`
- `backend/tests/conftest.py`
- `backend/tests/test_local_infrastructure.py`
- `docs/AI_ARCHITECTURE.md`
- `docs/ARCHITECTURE.md`
- `docs/DATABASE.md`
- `docs/DOMAIN.md`
- `docs/PROGRESS.md`
- `docs/ROADMAP.md`
- `docs/SECURITY.md`
- `frontend/playwright.config.ts`
- `frontend/src/features/reports/ReportPage.tsx`
- `frontend/src/features/reports/ScoreSummary.tsx`
- `frontend/src/features/simulations/SimulationPage.tsx`
- `frontend/src/features/simulations/realtime.ts`
- `frontend/src/shared/api/schema.d.ts`
- `scripts/tasks.mjs`

## Commit propuesto y cierre

```text
feat(voice): add provider-agnostic voice simulations
```

Cierre y commit autorizados por Xavier el 2026-10-15, junto al inicio del Checkpoint 19. Las mejoras adicionales de voz/IA se reservan para versiones posteriores, sin ampliar el alcance del 19. Checkpoints 20-25 no iniciados.

CHECKPOINT 18 VALIDADO Y APROBADO — cierre autorizado.

Nota de inventario del Checkpoint 22 (2026-10-19): se corrige el conteo de RLS para distinguir tablas de datos y catálogos RBAC estáticos. No cambia la entrega ni su aprobación histórica; la comprobación real queda en [la auditoría de seguridad](../SECURITY_AUDIT.md).
