# ADR-016 — Límites de transporte e identidad con caducidad

Fecha: 2026-10-19. Decisión implementada y verificada en el Checkpoint 22; Xavier autoriza su cierre y el inicio del 23 tras verificación técnica propia del agente el 2026-10-19. Checkpoint 21 cerrado en `febfc0b` con autorización de Xavier tras verificación técnica propia del agente.

## Problema

Los controles de tenant, permisos, sesión SQL y RLS ya existían, pero faltaban presupuestos globales antes del parseo. JSON malformado/profundamente anidado podía escapar del WebSocket de texto. Una identidad verificada al conectar no conservaba la caducidad del JWT para rechazar operaciones posteriores de esa conexión. También se detectaron respuestas de validación que reproducían valores suministrados y dependencias con avisos públicos.

## Decisión

Conservar dominio de simulación, autorización y persistencia. `VerifiedIdentity` conserva además `expires_at`; el adaptador valida fechas numéricas finitas y produce un instante UTC. La composición rechaza una identidad caducada antes de abrir otra transacción. El WebSocket usa el menor plazo entre llamada y JWT, y comprueba caducidad también al recibir un mensaje. Una reconexión obtiene un token actual del adaptador Auth existente. Sesión SQL, usuario activo, membresía y permisos se siguen revalidando.

El bearer sigue viajando exclusivamente por header REST o primer frame WS, con Origin explícito y plazo de diez segundos; nunca en URL, logs o disco del navegador. Se revisa la alternativa de ticket de un uso: no se añade otro protocolo de credenciales en esta entrega. WSS, caducidad aplicada y revocación SQL protegen el protocolo existente; un ticket futuro necesitaría consumo compartido atómico y una decisión propia.

Un middleware ASGI, dentro de CORS y del contexto de petición, limita el cuerpo a 1 MiB y diez segundos, exige tipo JSON para cuerpos no vacíos y rechaza duplicados, números no finitos y anidación excesiva. Las respuestas de rechazo son seguras y `no-store`. El decodificador WS comparte la validación JSON; máximo de texto 32 KiB. La entrada binaria conserva los controles existentes de voz: bloques de 64 KiB, total 4 MiB, máximo 30 segundos declarados y tipos/contenedores permitidos. El launcher local fija frames de 64 KiB y cola de ocho en Uvicorn.

`RateGuard` depende de un contrato de contador. El adaptador Redis realiza incremento y expiración en Lua atómicamente; los procesos comparten ventanas de sesenta segundos. Las claves contienen bucket y hash de dirección/sujeto, sin tokens ni texto. El presupuesto no se reinicia al cambiar JWT, sesión u organización. La variante en memoria tiene capacidad acotada y sólo es válida para desarrollo/pruebas. Producción exige Redis compartido y falla cerrada con 503 si no está disponible.

Valores iniciales configurables: 600 peticiones HTTP/minuto/dirección, 30 aperturas WS/minuto/dirección, 240 frames de texto WS/minuto/dirección y 300 transacciones autorizadas/minuto/sujeto. Las operaciones internas de una misma acción también pueden consumir transacciones. No se presenta la cuota de aperturas como límite de sockets simultáneos. El dimensionamiento, límites simultáneos del proxy y presupuesto monetario de proveedores deben ajustarse al despliegue/carga real.

La aplicación usa el peer ASGI; no acepta `X-Forwarded-For` como clave de cuota. El launcher local desactiva interpretación de proxy headers. Un hosting con proxy debe sanear cabeceras y configurar explícitamente las IP de proxies confiables en el servidor ASGI. Dejar todos los usuarios detrás de un único peer conserva seguridad pero comparte su cuota, por lo que exige configuración operativa antes de producción.

Los errores de validación omiten `input`/`ctx`; los errores inesperados no registran mensajes ni trazas potencialmente sensibles y devuelven un 500 genérico con request ID y `no-store`, o un cierre WS 1011 seguro. Se conservan eventos mínimos correlacionables. La observabilidad completa continúa en el 23.

## Arquitectura y verificación

Dominio sólo añade un valor temporal a la identidad; HTTP/WS, JSON, cuotas y adaptadores permanecen en infraestructura/composición compartida. Sin tablas, migraciones, grants, cambios de puntuación ni de calidad de voz. PyJWT se actualiza a 2.15.1 y cuatro dependencias npm transitivas reciben parches; los locks conservan reproducibilidad.

Pruebas negativas de transportes/identidad, Redis real con dos clientes, inventario de 33 tablas (30 con RLS forzada y tres catálogos RBAC de sólo lectura para runtime), Storage/Data API privados, error sin secretos y XSS almacenado renderizado como texto. [Auditoría](../SECURITY_AUDIT.md) y [Checkpoint 22](../checkpoints/CHECKPOINT-22.md) registran resultados y límites. No se certifica un hosting, navegador físico ni modelo real mediante estas pruebas locales.
