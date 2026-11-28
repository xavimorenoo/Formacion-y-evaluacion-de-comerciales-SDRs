# ADR-012 — Voz mediante ports y audio transitorio

Fecha: 2026-10-15. Estado: aceptado; Checkpoint 18 validado y aprobado por Xavier el 2026-10-15. Xavier eligió «API compatible configurable» para STT/TTS. El Checkpoint 17 está cerrado en `ec5aab4`.

## Contexto

La llamada por texto ya dispone de motor determinista, comandos idempotentes, reservas temporales de turno, coaching, ramas y evaluación sellada. Voz debe reutilizar esas garantías, permitir corregir una transcripción y continuar por texto ante un fallo. La especificación exige metadatos y no conservar audio por defecto. No se ha elegido un servidor ni se han proporcionado credenciales reales.

## Decisión

`SpeechToTextPort`, `TextToSpeechPort`, `VoiceRepository` y `VoiceCallAccess` separan proveedor, persistencia y acceso a simulaciones. Dominio usa dataclasses e invariantes; aplicación usa ports. HTTPX, SQLAlchemy, FastAPI, formatos PCM y micrófono pertenecen a adaptadores/fronteras. Bootstrap compone STT y TTS por separado, con modo fake o compatible. No hay SDK del proveedor ni dependencias nuevas.

La captura usa `MediaRecorder` con envío periódico de bloques WebSocket. Autenticación en el primer mensaje, Origin permitido y autorización de participante/revisión antes de recibir bytes. Máximo de 64 KiB por trama, 4 MiB y 30 segundos por captura; ventana de recepción de 45 segundos y hasta 100 capturas por llamada. Se ensambla el contenedor completo en memoria: los fragmentos de MediaRecorder no son archivos independientes. STT comienza al recibir `finish`; este MVP no ofrece hipótesis parciales, conversación simultánea ni interrupción del prospecto.

La transcripción se muestra y se puede editar. No avanza el motor. El usuario pulsa **Enviar** y el comando habitual recibe opcionalmente `voice_capture_id`. Un port específico valida propietario, organización, simulación, rama y revisión, y vincula la captura al comando en la misma transacción que confirma los turnos. Un replay idéntico es idempotente; reutilizarla en otro comando se rechaza. Texto original de STT y texto confirmado pueden diferir y quedan identificados en sus registros correspondientes.

TTS acepta únicamente el ID de un turno PROSPECT ya confirmado en la ruta efectiva y autorizado para ese participante. El cliente no proporciona texto arbitrario ni contexto privado del escenario. El adaptador recibe sólo el texto confirmado. Se valida el WAV completo y su tamaño antes de responder en bloques de 64 KiB; el navegador reúne el contenido acotado y utiliza un URL de objeto para reproducirlo. No se promete reproducción progresiva desde el proveedor. Reintentar síntesis es explícito y puede consumir otra llamada; sólo se conservan los primeros metadatos por turno.

Antes de STT/TTS se reserva una espera mediante el mecanismo de lease existente, sin crear turnos ficticios. El proveedor se ejecuta fuera de SQL, con deadline global de 25 segundos, timeout HTTP configurable de 20 por defecto y concurrencia por adaptador. La reserva tiene TTL acotado a 30 segundos. Finalización, error o desconexión liberan la espera y recuperan el reloj. Si la identidad fue revocada, no se utiliza acceso privilegiado para limpiar: el TTL y la siguiente operación autorizada recuperan la reserva. Una llamada ya caducada no se reactiva al pedir voz.

Cada lectura/escritura usa identidad verificada y autorización vigente. Después de esperar al proveedor se abre otra transacción, se bloquea la organización y se reautoriza/revalida rama y revisión. Una revocación impide guardar/devolver el resultado. Desconectar cancela el trabajo local; esto no garantiza que un proveedor remoto interrumpa su cómputo.

`pein.simulation_voice_segments` conserva únicamente transcripción/texto confirmado, speaker, IDs, proveedor/modelo, tipo, número de bytes, duración de captura, duración declarada por STT cuando existe, confianza opcional y latencia. No hay bytes, rutas de archivo ni claves de Storage. La migración `374546a75919` añade RLS forzada, FK compuestas y permisos mínimos; runtime sólo puede actualizar el vínculo `command_id`, una vez y de forma coherente. El worker no recibe grants nuevos.

El informe propio añade una proyección de duraciones para los turnos efectivos, sin modificar `EvaluationResult`, rúbrica, fuente/hash, puntuación Overall o condiciones de benchmark. Sólo con cobertura completa muestra porcentaje por audio. Capturas descartadas/no enviadas y ramas ajenas a la ruta efectiva no cuentan; una mezcla texto/voz muestra cobertura parcial y conserva la aproximación por palabras. La medida usa duración de grabación (incluye silencios, excluye mute) y primera síntesis, no tiempo de habla detectado ni escucha real. Informes de manager y hiring mantienen `voice_statistics=null`: no se amplía el acceso a metadatos privados del participante.

## Contrato compatible

STT: multipart `POST /audio/transcriptions` con archivo, modelo, idioma `es` y `response_format=verbose_json`. Requiere texto válido; duración y confianza sólo se conservan si están presentes y son válidas. No se deriva confianza de log-probabilidades.

TTS: JSON `POST /audio/speech` con modelo, texto confirmado, voz y `response_format=wav`. Salida PCM WAV, hasta 10 MiB y 180 segundos, con canales/frecuencia/ancho de muestra admitidos. Modelos y voces dependen del servidor; la palabra «compatible» no certifica cualquier implementación.

URLs/modelos explícitos, HTTPS salvo loopback, sin credenciales embebidas ni redirecciones; claves sólo backend. Errores seguros, sin exponer respuestas del proveedor. Sin reintentos automáticos ni cambio silencioso a fake. El fake STT da un ejemplo fijo y el fake TTS un tono de 250 ms, ambos identificados en UI e informes.

## Consecuencias y verificación

El MVP funciona por turnos y conserva una ruta de texto utilizable con permisos denegados, navegador incompatible, timeout o error de reproducción. Al cancelar/desmontar se cierran WebSocket, tracks, analizador, reproducción y URLs temporales. Consultas por usuario/tenant, `no-store` y ninguna caché privada PWA.

Unidades cubren contratos, límites, adaptadores, reloj y ciclo de captura; integración usa ASGI real, Auth/PostgreSQL locales, RLS, vinculación atómica, candidato, revocación y desconexión. E2E usa micrófono sintético del navegador y reproducción nativa. En este Windows, Chromium de Playwright rechaza `getUserMedia` con `NotSupportedError` incluso en una sonda mínima; Edge instalado sí funciona con el mismo dispositivo sintético. La evidencia de voz se obtiene con `PEIN_E2E_CHANNEL=msedge`, sin sustituir MediaRecorder ni Audio.

Calidad/latencia del proveedor real, micrófono físico, Safari/iOS y políticas reales de autoplay requieren validación adicional. La retención del proveedor elegido es externa a Pein. Almacenar audio requeriría otra decisión explícita de consentimiento, retención, Storage privado, borrado conjunto y permisos; no se incorpora anticipadamente. Auditoría exhaustiva en el 22, performance/telemetría en el 23 y guía de instalación/uso/admin en el 25.

Referencias primarias: [MediaRecorder](https://developer.mozilla.org/en-US/docs/Web/API/MediaRecorder), [getUserMedia](https://developer.mozilla.org/en-US/docs/Web/API/MediaDevices/getUserMedia), [vLLM STT](https://docs.vllm.ai/en/stable/serving/online_serving/speech_to_text/), [Supabase RLS](https://supabase.com/docs/guides/database/postgres/row-level-security).
