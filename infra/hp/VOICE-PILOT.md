# Piloto de voz local en el HP

El proyecto `pein-hp-voice` usa contenedores, volúmenes y credenciales propios. Utiliza una cuenta y un escenario ficticios. El perfil inicial funciona con Docker Desktop en modo Linux amd64. Los archivos de modelos y TLS viven en `.cache/hp-voice`. Ejecuta el piloto desde un clon del servidor que esté fuera de carpetas sincronizadas.

## Preparar el entorno aislado

1. En el HP, revisa `tailscale serve status`. Reserva un puerto HTTPS libre para el piloto y acceso limitado a las personas que lo probarán. El ejemplo usa HTTPS 8443 y la web local 8090. Usa el nombre privado real sólo en la variable local. [Tailscale Serve](https://tailscale.com/docs/reference/tailscale-cli/serve)

   ```powershell
   $origin = Read-Host 'Origen HTTPS del piloto con puerto, sin barra final'
   .\infra\hp\Initialize-Pein.ps1 -VoicePilot -PublicOrigin $origin
   .\infra\hp\Initialize-VoiceAssets.ps1
   .\infra\hp\Validate-Pein.ps1 -ProjectName pein-hp-voice
   . .\infra\hp\Pein.ps1 -ProjectName pein-hp-voice
   Pein build
   Pein up -d --wait --wait-timeout 300
   tailscale serve --bg --https=8443 http://127.0.0.1:8090
   ```

2. Abre el origen privado y crea una cuenta con dominio `example.test` y una organización de pruebas. El piloto confirma automáticamente la cuenta aislada. Publica un escenario ficticio de compras que permita suficientes turnos para completar la medición. Anota el UUID de esa organización.
3. En `.cache/hp-voice/.env.hp` asigna a `PEIN_REALTIME_VOICE_ORGANIZATIONS` una lista JSON con ese único UUID entre comillas simples de dotenv. Ejecuta `Pein up -d --wait --wait-timeout 300 api`. La interfaz y el socket comprobarán la habilitación por organización.

Los pesos se descargan desde revisiones fijadas y se verifican con SHA-256. El tráfico entre Pein y su pasarela de inferencia usa HTTPS y una CA privada sólo en API y worker. Los contenedores de modelos quedan en una red interna y el audio temporal usa memoria. El modelo de voz se ejecuta en un servicio separado con las dependencias fijadas de Piper. [Whisper.cpp](https://github.com/ggml-org/whisper.cpp) · [Qwen3 1.7B Q8](https://huggingface.co/Qwen/Qwen3-1.7B-GGUF) · [Voz de Piper](https://huggingface.co/rhasspy/piper-voices/raw/b9110752e0ab85cfcf6fc4606b9a08df4c5c1c25/es/es_ES/davefx/medium/MODEL_CARD)

## Medir y decidir

En el HP con Node 22, las dependencias del repositorio y Edge instalado, ejecuta `node scripts/benchmark-voice.mjs "$origin"`. El comando comprueba el origen configurado del proyecto aislado y abre el navegador. Inicia sesión con la cuenta ficticia y pulsa **Practicar por texto** para obtener un intento nuevo con el coach desactivado. El medidor usa una sola conexión de voz para ese intento, reproduce las respuestas de 30 frases sintéticas y cuelga al terminar. Mantén la ventana en primer plano.

La medición incluye 560 ms de silencio de detección, el transporte Tailscale, la inferencia y la salida de audio del navegador. La consola devuelve cantidad de turnos, mediana, percentil 95, etapa de error si lo hubo y picos muestreados de CPU y RAM por servicio. El resultado pasa con los 30 turnos completos, sin errores, mediana de hasta 1500 ms y p95 de hasta 3000 ms. La detección con micrófono real, el eco, las interrupciones y el realismo requieren las pruebas manuales del piloto.

Para apagar el piloto, vacía la lista de organizaciones, recrea `api` y usa `tailscale serve --https=8443 off` y `Pein down` desde el contexto `pein-hp-voice`. Conserva los informes de prueba conforme a la revisión del propietario. El despliegue en la instancia habitual requiere el visto bueno sobre las mediciones y la calidad de conversación.
