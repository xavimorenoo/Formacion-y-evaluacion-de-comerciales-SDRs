# Auditoría de seguridad — Checkpoint 22

Fecha: 2026-10-19. Auditoría local de código, dependencias y servicios reales de pruebas. Verificación técnica completada y cierre aprobado por Xavier el 2026-10-19; resultados finales en [Checkpoint 22](checkpoints/CHECKPOINT-22.md). No se ha desplegado ni se ha probado un proveedor IA real.

## Revisión para la publicación de v0.1.0

El escáner revisa los archivos versionados y, con `--staged`, los contenidos que entrarán en el próximo commit. Con `--history` también revisa rutas y cambios del historial. Los builds de la PWA solo aceptan los recursos públicos declarados en la configuración de Vite.

La auditoría actualizó Mako, Nginx y las imágenes fijadas del servidor. El build aplica las actualizaciones de seguridad disponibles de Alpine a PostgreSQL, Auth, Storage y Redis. El proxy escucha en loopback para Tailscale Serve y mantiene la administración de Auth, PostgreSQL, Storage y Redis en la red interna de Docker.

Quedan avisos de dependencias de desarrollo de npm y de componentes incluidos en las imágenes oficiales de terceros, entre ellos Auth y Storage. Las actualizaciones de Alpine cubren los paquetes del sistema operativo. Los componentes que vienen compilados o empaquetados por el proveedor requieren una versión corregida de su imagen. Las comprobaciones de esta entrega corresponden a un entorno aislado con proveedores de IA simulados.

## Hallazgos y correcciones

| ID | Evidencia inicial | Corrección |
| --- | --- | --- |
| S22-01 | Cuerpos HTTP sin límite global antes del parseo y ausencia de cuotas de transporte | 1 MiB/10 s, tipo JSON, cuotas por peer/sujeto y Redis compartido atómico |
| S22-02 | JSON malformado, binario o anidado escapaba de `receive_json` en texto | Decodificador acotado, error controlado y recuperación de conexión autenticada; frame excesivo cierra 1009 |
| S22-03 | JWT comprobado al conectar sin conservar su vencimiento en la identidad de la conexión | Instante UTC en identidad, comprobación antes de transacción/tras recibir y timeout WS hasta caducidad |
| S22-04 | Valores JWT inesperados y JSON anidado de proveedor podían producir excepciones no controladas | Fechas finitas/tipadas y rechazo seguro de payloads/JSON del proveedor sin fallback a texto arbitrario |
| S22-05 | Errores de validación podían reproducir el input; fallo inesperado HTTP/WS sin política segura uniforme | Sólo tipo/ubicación/mensaje, 500 genérico o cierre WS 1011, sin texto/traza sensible en log, `no-store`, request ID HTTP y `nosniff` |
| S22-06 | Cuatro paquetes npm transitivos y dos avisos en PyJWT 2.14.0 | Actualizaciones compatibles de lockfiles; PyJWT mínimo 2.15 y resuelto 2.15.1 |
| S22-07 | Producción podía aceptar configuración Auth/orígenes HTTP y cuotas sin Redis compartido | Validación de configuración al arrancar; memoria sólo en desarrollo/pruebas |

Se reprodujeron cinco fallos en las primeras pruebas negativas, un caso de excepción inesperada WS y tres tipos inválidos del subject JWT: nueve casos negativos en total. Las correcciones pasan en la suite completa de 409 pruebas backend. El escáner encontró únicamente el marcador ficticio de redacción de `test_bounded_readiness.py`; se documenta una excepción exacta cubierta por prueba, sin excluir carpetas de tests ni imprimir valores.

## Matriz de revisión

| Superficie | Control y evidencia |
| --- | --- |
| IDOR/tenant leakage | Predicados de organización/propietario, contexto por transacción y suite real de identidad, escenarios, llamadas, reportes, dashboards, selección, voz, benchmarks y aprendizaje |
| Acceso roto | Permisos backend, separación Candidate/personal, revocación y soporte explícito; `user_metadata`/claims no conceden permisos |
| JWT/sesión | Algoritmos cerrados, issuer/audience, firma remota HS256 o JWKS asimétrico, Auth `/user`, cuenta confirmada, `auth.sessions`, expiración del token y reautorización tras I/O |
| RLS/Storage | 33 tablas: 30 de datos con RLS activada/forzada y tres catálogos RBAC estáticos, sólo legibles por runtime; rol sin bypass y esquema no expuesto. Prueba real de lectura/subida/firma de URL denegadas a anon y usuario sobre un bucket privado |
| Prompt injection | Prospecto sólo elige un plan de facts/frases permitidos; texto arbitrario no se publica. Análisis/evaluación requieren evidencia y generador produce borrador revisable, sin autopublicación. Corpus adversario existente y dos nuevos rechazos de JSON del proveedor |
| XSS | React escapa texto; no se usan sinks HTML arbitrarios. URLs editoriales sólo HTTP(S). Nuevo E2E guarda markup en un perfil y verifica texto visible, ausencia de nodos/diálogos ejecutados y storage vacío |
| CSRF | API exige bearer explícito y no usa cookies autenticantes; no hay autoridad ambiental de cookie que proteger con un token CSRF. Si cambia esa arquitectura debe revisarse |
| CORS/Origin | Lista explícita, sin credenciales CORS, HTTPS en configuración productiva, preflight y WS con Origin comprobado |
| Límites | Redis atómico entre procesos, TTL no extendida por abuso, 429/Retry-After, rechazo cerrado ante fallo de Redis, cuota por sujeto estable ante refresh, cuerpos/frames/audio acotados |
| Secretos | Escáner local de archivos e historial con resultados sólo de ubicación/categoría, `.env`/caché ignorados y ausencia de persistencia de credenciales en navegador |
| Subidas | No hay subida de archivos generales. HTTP no JSON se rechaza con 415. Voz mantiene MIME, cabecera de contenedor, bytes y duración declarada acotados, sin retención de audio. No se certifica la duración real de un contenedor comprimido aportado por un cliente hostil; un servidor STT real debe limitar también su decodificación |
| PWA | Worker/cache sólo públicos, sin JWT/transcript/informes/audio persistidos; suite de producción del 21 se repite con las nuevas fronteras |

## Presupuestos y operación

La comprobación de inventario corrigió una cifra heredada de los documentos anteriores: 33 era el total de tablas del esquema, no el número con RLS. Son 30 con RLS forzada y `roles`, `permissions`, `role_permissions` como catálogos estáticos sin datos tenant y sin INSERT/UPDATE/DELETE para runtime. Se corrigen las referencias de los checkpoints 18-21 y se verifica cada permiso; no se amplía acceso ni hace falta una migración.

Las cuatro variables `PEIN_RATE_*` de [.env.example](../.env.example) controlan ventanas de sesenta segundos. El presupuesto de identidad cuenta transacciones autorizadas, incluidas las de una misma acción. Redis debe compartirse entre procesos y disponer de memoria/operación adecuadas; no es un control de gasto de la cuenta del proveedor IA. Ventanas y cuotas iniciales no sustituyen medir carga ni limitar concurrencia en el proxy.

La clave de dirección usa exclusivamente el peer ASGI. El launcher de desarrollo no interpreta cabeceras proxy. En producción, sanearlas en el proxy y configurar su lista de confianza en Uvicorn; no aceptar comodines. Si no se configura, todos los clientes del mismo peer comparten su cuota. Health/readiness quedan fuera de las cuotas para poder observar una caída de Redis.

El escáner es detección por patrones, no prueba de ausencia de cualquier secreto. Revisa snapshot e historial de texto; los blobs binarios no se inspeccionan. Las excepciones se limitan a claves públicas, ejemplos locales/reservados y un marcador ficticio conocido de pruebas. No sustituye rotación de credenciales si se descubre una filtración.

## Límites pendientes del despliegue

No hay hosting elegido. Antes de producción hay que comprobar TLS/WSS, CSP del frontend con los destinos concretos de Auth, cabeceras del servidor estático, red privada de DB/Redis/Storage, proxies confiables, límites simultáneos y presupuesto de proveedores. Las cabeceras añadidas en esta entrega corresponden a la API; no se afirma que exista una CSP del hosting estático.

Docker Desktop publica puertos de Supabase más allá de loopback en esta máquina, limitación ya observada y documentada en [infra/README](../infra/README.md#red-local). La auditoría no aplica cambios globales de firewall ni configura un servicio productivo sobre este stack local. Mantenerlo en una red de desarrollo de confianza y detenerlo tras su uso sigue siendo una restricción operativa.

No se ha evaluado un modelo real ni se garantiza detectar toda inyección semántica. Safari/instalación física conservan los límites aceptados al cerrar el 21. Xavier autoriza el cierre del 22 tras verificación técnica propia del agente y el inicio del 23; observabilidad completa, CI/CD y puesta en producción permanecen en 23-25.

## Reproducir

```powershell
npm run check
npm run test:integration
npm run security:scan
npm audit
$env:PEIN_E2E_CHANNEL = 'msedge'
npm run test:e2e -- security-boundaries.spec.ts benchmarks.spec.ts text-simulation.spec.ts voice-simulation.spec.ts hiring.spec.ts learning-library.spec.ts shell-pwa.spec.ts
npm run test:pwa
```

Las pruebas usan cuentas/buckets/claves Redis exclusivos con limpieza acotada. Pytest separa el namespace de desarrollo y eleva cuotas de las regresiones; los tests dedicados fijan cuotas pequeñas y comprueban Redis real. Los E2E conservan los valores normales del launcher. No ejecutar suites de navegador simultáneas porque comparten el puerto 8000; tampoco reconstruir `dist` durante el E2E PWA que representa temporalmente una segunda release.

Una repetición detectó una carrera heredada del fixture de evaluación: el worker real podía completar el trabajo entre el POST y el UPDATE que intentaba aplazarlo. El trigger de inmutabilidad lo rechazaba correctamente. El fixture ahora adelanta únicamente el reloj de esa petición para agendar el trabajo de forma atómica fuera del despachador; los workers directos usan el mismo reloj de prueba. El caso que prueba el dispatcher real vuelve a habilitar expresamente su propio trabajo. No se cambian el evaluador productivo ni sus garantías de inmutabilidad.

Para dependencias Python, exportar requisitos fijados de `backend/uv.lock` y ejecutar `pip-audit` sobre ese inventario, incluidas herramientas de desarrollo; no auditar sólo el entorno temporal de la herramienta. El resultado está ligado a la fecha de consulta.

## Fuentes contrastadas

- [OWASP API4: consumo de recursos](https://api-security.owasp.org/editions/2023/en/0xa4-unrestricted-resource-consumption/).
- [Supabase: sesiones y revocación](https://supabase.com/docs/guides/auth/sessions), [seguridad del producto](https://supabase.com/docs/guides/security/product-security), [changelog](https://supabase.com/changelog). El lector web no admite el content-type de `changelog.md`; se contrastó la versión HTML. No se usan los adaptadores de servidor/.NET de las deprecaciones revisadas.
- [RFC 7519: NumericDate y exp](https://www.rfc-editor.org/rfc/rfc7519.html#section-4.1.4).
- [Redis: contador y rate limiting](https://redis.io/docs/latest/commands/incr/).
- [PyJWT: correcciones de 2.15](https://pyjwt.readthedocs.io/en/stable/changelog.html), [aviso de payloads anidados](https://github.com/advisories/GHSA-42vr-xj54-vc7v), [aviso adicional de claves](https://github.com/advisories/GHSA-x33g-cr3x-6449).
- [PyPA pip-audit](https://github.com/pypa/pip-audit); npm audit consultado contra el registro con los paquetes fijados del proyecto.
