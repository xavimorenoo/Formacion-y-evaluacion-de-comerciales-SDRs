# Pein

SaaS web responsive y PWA para selección, formación y evaluación de comerciales y SDRs mediante simulaciones de llamadas con IA.

## Uso y documentación

- **Usar una instancia existente.** Abre la URL HTTPS que te facilite su administrador. Visita `/install` para instalar Pein desde un navegador compatible. Una instancia compartida con Tailscale Serve requiere acceso autorizado a la red correspondiente.
- **Instalar tu propia instancia.** Empieza con la guía de desarrollo local de abajo. Para un servidor Windows con Tailscale Serve, usa [el paquete Docker del HP](#despliegue-con-tailscale-serve). La [guía de instalación y administración](docs/INSTALLATION_AND_USER_GUIDE.md) cubre el registro, los equipos y las prácticas. La [guía PWA](docs/PWA.md) explica la instalación en móviles y ordenadores.

La IA y voz usan proveedores **fake por defecto**: respuestas simuladas, transcripción de muestra y tono TTS. Los adaptadores compatibles requieren endpoints/modelos y credenciales configurados y probados por el operador. Las mejoras cualitativas adicionales quedaron aplazadas por el propietario. No guardar secretos en Git ni en `VITE_*`.

| Documento | Finalidad |
| --- | --- |
| [Preparación para producción](docs/PRODUCTION_READINESS.md) | Evidencia de cierre, límites y requisitos operativos pendientes. |
| [Arquitectura](docs/ARCHITECTURE.md) | Módulos, capas y decisiones de Clean Architecture/SOLID. |
| [Dominio](docs/DOMAIN.md) y [base de datos](docs/DATABASE.md) | Reglas, persistencia, migraciones y RLS. |
| [Arquitectura IA](docs/AI_ARCHITECTURE.md) | Contratos de proveedores y límites. |
| [Seguridad](docs/SECURITY.md) y [auditoría](docs/SECURITY_AUDIT.md) | Controles, hallazgos y evidencia. |
| [Observabilidad](docs/OBSERVABILITY.md) | Salud, logs, métricas y mantenimiento. |
| [CI/CD](docs/CI_CD.md) | Checks automatizados y reproducción en desarrollo. |
| [Infraestructura local](infra/README.md) | Stack de desarrollo; no es el Compose del HP. |
| [Roadmap](docs/ROADMAP.md), [checkpoints](docs/checkpoints) y [decisiones](docs/decisions) | Alcance aprobado y trazabilidad histórica. |
| [Progreso al cierre](docs/PROGRESS.md) | Acta histórica; el estado operativo vigente se resume aquí. |

Los registros históricos conservan los planes y resultados de cada fase; no indican funcionalidades pendientes de desarrollar.

## Desarrollo local

Versiones utilizadas: Node 22.19.0, npm 11.19.1, Python 3.12 y uv 0.12.11. Node admite la rama 22 desde 22.13 o la rama 24 y superiores; Python requiere la rama 3.12. Locks: `package-lock.json` y `backend/uv.lock`. Docker Desktop debe estar abierto con contenedores Linux/Compose.

Desde la raíz:

```powershell
npm run setup
npm run dev:infra
npm run dev
```

Si npm tiene otra versión, usar `npx --yes npm@11.19.1 run setup`. `uv` obtiene Python 3.12; también se admite `PEIN_UV_EXECUTABLE` o `.tools/uv/bin/uv.exe` en Windows. `dev:infra` genera credenciales locales, inicia Supabase, provisiona roles, aplica Alembic y espera Redis/worker. No requiere Supabase cloud.

| Servicio de desarrollo | Dirección |
| --- | --- |
| Frontend | `http://127.0.0.1:5173` |
| API / salud / readiness | `http://127.0.0.1:8000` · `/health` · `/ready` |
| Supabase Auth/API | `http://127.0.0.1:15421` |
| Studio / correo Mailpit | `http://127.0.0.1:15423` / `http://127.0.0.1:15424` |
| PostgreSQL / Redis | `127.0.0.1:15432` / `127.0.0.1:16379` |

Registrarse en `/login`, abrir Mailpit y seguir el enlace de confirmación. La sesión permanece en memoria: recargar o cerrar la pestaña exige volver a entrar. Crear una organización en **Mi espacio** concede `OrganizationAdmin` a su creador.

Con API e infraestructura iniciadas, `npm run seed:local` prepara cuentas de prueba; sus contraseñas aleatorias quedan en `.cache/demo-accounts.json`, ignorado. Para SuperAdmin local: `npm run admin:local -- grant-superadmin UUID_DEL_PERFIL`. El manual explica revocación y diferencia entre perfil Pein e identidad Auth. No utilizar estos comandos locales en el HP.

Ctrl+C detiene API/Vite. `npm run infra:down` detiene solo el stack local de Pein y conserva volúmenes. Se ha observado publicación de algunos puertos Supabase en todas las interfaces: mantenerlo en una red de desarrollo de confianza; no usarlo como despliegue de servidor.

## Despliegue con Tailscale Serve

El paquete [infra/hp](infra/hp) conserva PostgreSQL/Supabase Auth/Storage, Redis y Dramatiq, y empaqueta API/migraciones y frontend estático para Docker. No cambia código de producto ni migraciones aprobadas.

| Recurso propuesto | Pein |
| --- | --- |
| Proyecto y Compose | `pein-hp` · [infra/hp/compose.yaml](infra/hp/compose.yaml) |
| Puerto local por defecto | `127.0.0.1:8089` |
| HTTPS privado | Origen HTTPS de tu dispositivo, configurado en Tailscale Serve |
| Configuración privada | `.cache/hp/.env.hp`, generada en el servidor e ignorada |

Comprueba primero los puertos libres. Configura Tailscale Serve para reenviar únicamente el puerto local de la web y conserva la aplicación en la raíz `/` de su origen HTTPS. Pein usa bearer en memoria y el proxy descarta cookies.

Desde PowerShell en el servidor, define `$origin` con la URL HTTPS exacta de Serve y prepara las credenciales una sola vez:

```powershell
.\infra\hp\Initialize-Pein.ps1 -PublicOrigin $origin
.\infra\hp\Validate-Pein.ps1
. .\infra\hp\Pein.ps1
Pein build
Pein up -d --wait --wait-timeout 300
```

El inicializador solicita SMTP y oculta la contraseña. Si necesitas otro puerto local, usa `-HttpPort`. Comprueba SMTP, `/api/ready`, el registro y la instalación PWA. Antes de actualizar, guarda una copia cifrada fuera del servidor y comprueba cómo se restaura. El [script de copia](infra/hp/Backup-Pein.ps1) exporta contenido sensible a un destino externo que el operador debe proteger.

## Contribuciones y datos privados

El propietario mantiene la rama oficial. Las contribuciones se coordinan por invitación. Consulta el [permiso de uso e instalación](LICENSE). Activa el escáner para los próximos commits con `git config --local core.hooksPath .githooks`. Conserva las claves, las copias de datos y la configuración de cada instalación en sus ubicaciones privadas.

## Verificación en desarrollo

```powershell
npm run check
npm run db:check
npm run test:integration
npm run test:e2e
npm run test:pwa
npm run security:scan
```

Integración/E2E/PWA requieren el stack local y crean sus propios datos; no ejecutarlas contra el servidor con datos reales. [Pein CI](.github/workflows/ci.yml) automatiza calidad, integración/E2E/PWA y construcción del worker con permisos de lectura y proveedores fake. No despliega ni publica imágenes automáticamente.
