# Checkpoint 25 — Revisión final y guía operativa

Inicio: 2026-10-31; cierre técnico: 2026-11-01. Autorizado por Xavier tras delegar y aprobar el cierre técnico del 24 (`474acc4`, cuatro checks GitHub aprobados). Xavier solicita además la validación delegada de sus pasos manuales y el dictamen de cierre del desarrollo. Esa validación está completada: checkpoint 25 cerrado técnicamente y desarrollo previsto en los checkpoints 0–25 completado. Commit/push de esta entrega autorizados por Xavier el 2026-11-01 para origin/main; sin despliegue del servicio.

## Alcance

- Revisar arquitectura, migraciones, seguridad, backups/restauración, salud, observabilidad, rendimiento, escalabilidad y operación.
- Entregar `docs/PRODUCTION_READINESS.md` y `docs/INSTALLATION_AND_USER_GUIDE.md`, con instrucciones de servidor, usuario y administrador contrastadas con una instalación limpia.
- Comprobar roles, recorridos principales, responsive/PWA y accesibilidad con evidencia y límites explícitos.
- Resolver los pendientes técnicos acotados que impidan una operación correcta, conservando Clean Architecture, SOLID y la historia Alembic.

No se anticipan CRM/RAG/LMS/pagos ni mejoras de calidad de voz/IA, aplazadas por Xavier. No se despliega automáticamente ni se cambian políticas del repositorio. Hosting/TLS, credenciales de servicios externos y pruebas físicas se distinguen de lo realmente validado.

## Entrega y decisiones

- [INSTALLATION_AND_USER_GUIDE](../INSTALLATION_AND_USER_GUIDE.md): instalación limpia local, configuración/precedencia, cuentas y confirmación, primer administrador, roles, entrenamiento/selección, PWA, operación remota, actualizaciones, backups/restauración y diagnóstico.
- [PRODUCTION_READINESS](../PRODUCTION_READINESS.md): dictamen de preparación, pruebas y condiciones de lanzamiento por responsable. Revisión de arquitectura, seguridad, salud, observabilidad, rendimiento, escala y accesibilidad; no se afirma que el servicio esté desplegado.
- Alembic `c7e8b4d2a190` fija `search_path = pg_catalog, pg_temp` en cinco guards invoker, conservando lógica/grants/RLS. Nueva prueba de catálogo y actualización del inventario de head. Ninguna tabla nueva.
- Parches de Zod 4.6.7, Vite 7.3.7, Vitest 4.1.12, fast-uri/serialize-javascript y certifi 2026.10.23. Locks reproducibles; no se añaden librerías de producto ni se fuerza una bajada incompatible del tooling.
- Documentos principales enlazan la guía y distinguen resultados históricos de estado actual. Se documentan las tres validaciones IA con Pydantic en aplicación; dominio sigue siendo Python puro, I/O a través de ports. No hay refactor del motor. La pasada manual delegada final corrige el patrón UUID nativo del formulario React de soporte.

## Verificación técnica

Entorno: Windows/PowerShell/Docker Desktop, servicios Supabase/PostgreSQL 17 y Redis reales; LLM/STT/TTS fake. El entorno aislado de suites locales usa Python 3.12.10; la instalación limpia comprobada y la CI fijan 3.12.14 (el proyecto admite la rama 3.12). Las pruebas no llaman servicios de pago. CI de la base verificada en el 24; el resultado de CI de esta entrega debe comprobarse por su SHA antes del despliegue.

| Comprobación | Resultado |
| --- | --- |
| `npm run check` + frontend final | PASS de la base: Ruff/formato, mypy 318 fuentes, 420 backend, 62 frontend y tests del escáner. Tras corregir SupportPanel se repiten ESLint, TypeScript, 62 frontend y build: PASS, 64 recursos/910,09 KiB. |
| `npm run test:integration` | PASS: 87 pruebas, 420 deselected, 926,84 s. Incluye guard functions, evaluación, contratación, aislamiento y revocación reales. |
| Migración local / `db:check` | PASS: head c7e8b4d2a190, sin drift. |
| Instalación limpia final | PASS: copia sin `.env`/dependencias; npm 11.19.1, Python 3.12.14, locks iguales, setup y build; comando API factory arranca y responde health 200 en puerto temporal, modo test sin infraestructura. |
| Migraciones aisladas | PASS: downgrade a padre/re-upgrade del cambio nuevo y upgrade de toda la historia sobre esquemas vacíos; 34 tablas/31 FORCE RLS, check sin drift. |
| Backup/restauración SQL | PASS: dump completo restaurado sin errores en contenedor sin red/puertos; coinciden datos/Auth/extensiones/roles/guards/RLS. Runtime sin tenant no lee organizaciones. No prueba objetos Storage ni un Auth cloud recuperado. |
| Administrador local real | PASS: CLI grant/revoke, ambos idempotentes, soporte auditado y denegación de acceso de negocio ajeno. Cuentas temporales eliminadas por su fixture. |
| Arquitectura AST | PASS: 39 archivos domain, 54 application; sin dependencias de transporte/ORM/infra. Tres validadores Pydantic explícitos en aplicación. |
| Advisors Supabase | 0 ERROR / 166 WARN: desaparecen cinco mutable search_path; quedan 134 initplans y 32 políticas permisivas para medición de carga. |
| Auditorías npm/Python | Producción npm 0; Python 0. Npm completo 23 (2 low/21 moderate, 0 high/critical), todos de desarrollo y documentados. |
| Imagen worker | PASS: build con lock actualizado, imports como usuario no root y certifi final; worker local recreado y healthy, round trip de cola OK y certifi 2026.10.23 comprobado dentro del proceso real. Sin publicación de imagen. |
| Contrato API | `npm run api:types` PASS, `git diff --exit-code -- frontend/src/shared/api/schema.d.ts` sin cambios. |
| Secretos/historial | PASS: 560 archivos e historial, cero hallazgos. Backups, claves y cuentas no entran en Git. |
| Enlaces y diff | PASS: 162 enlaces locales en los 15 documentos modificados, ninguno roto; `git diff --check` PASS. |
| Estado local final | `npm run infra:status` PASS tras actualizar worker; servicios conservados. Se mantiene el aviso de puertos Supabase del stack de desarrollo. |
| E2E aplicación | 50 casos cubiertos: 46 PASS en el lote completo limitado a 20 minutos + 4 PASS móviles en lote complementario (3,4 min), un worker/cero retries. El comando completo agotó presupuesto y no se declara verde. |
| PWA producción | PASS: ocho pruebas, 2,2 min en la revisión inicial y nueva pasada de ocho PASS/1,6 min tras corregir SupportPanel; escritorio/Android/iPhone/tablet emulados, incluyendo caché privada, offline y actualización de worker conservando llamada activa. |

Incidencias de verificación conservadas: la primera integración fue invalidada por actualización concurrente/bloqueo de certifi y por dos aserciones de inventario. Se reparó el entorno, se ajustó el inventario al nuevo esquema y se repitió toda la suite: 87 PASS. El primer setup limpio de Python falló por enlaces administrados previos; setup final con carpeta Python nueva y copia de archivos PASS. No se ocultan estos intentos como resultados aprobados.

En la primera pasada E2E pasaron 49/50: el editor quedó en login tras crear borrador; no hay causa demostrada. Repetición aislada desktop/mobile: 2 PASS, sin cambiar timeouts, retries o lógica de producto. La pasada completa siguiente, sin integración concurrente, verifica 46 casos (incluido el editor en ambos dispositivos) y alcanza el límite global de veinte minutos de CI antes de iniciar los otros cuatro. El comando termina con código 1 por presupuesto global, no es una suite completa verde. Los cuatro casos móviles restantes pasan aparte con el mismo config/timeout/retries, 3,4 min: 50 casos con resultado final PASS por lotes. No se atribuye el primer incidente a carga sin evidencia.

Comando complementario exacto: `npm exec --workspace frontend -- playwright test --project=mobile e2e/text-simulation.spec.ts e2e/voice-simulation.spec.ts`, con `CI=true` y `PEIN_E2E_CHANNEL=msedge`. El workflow y sus límites no cambian; CI de esta entrega debe aprobarse antes de desplegar.

## QA de interfaz

Flujo explícito adicional: `/login` → **Instalar Pein y ayuda de conexión** → `/install` → **Ver ayuda sin conexión** → `/offline`. Playwright existente con canal msedge; `Browser plugin not available`. Capturas sin cuentas/credenciales fuera del repositorio, revisadas visualmente. Escritorio 1365×900 y móvil 412×839. La suite PWA añade emulación de iPhone/tablet; no demuestra WebKit o hardware físico.

| Control | Resultado observado |
| --- | --- |
| Identidad de página | PASS: ruta `/install` y título Pein · Instalar y conexión. |
| Página no vacía | PASS: encabezado y guía visibles. |
| Overlay de framework | PASS: no hay overlay Vite. |
| Consola | PASS: cero errores de consola/pageerror en el flujo público. |
| Capturas/responsive | PASS: escritorio/móvil, sin desbordamiento horizontal ni recortes de contenido. |
| Interacción | PASS: enlaces cambian a instalación y ayuda offline con estado visible. |

Capturas locales: `checkpoint25-desktop.png` y `checkpoint25-mobile.png` en la carpeta de visualizaciones de la sesión; no se añaden a Git. Las suites de roles/práctica aportan cobertura funcional adicional. Quedan accesibilidad con lector de pantalla/zoom y dispositivos físicos para el entorno final.

## Hallazgos y límites operativos

- La nueva migración es reversible, pero un ensayo de `downgrade base` histórico falla por políticas RLS dependientes de `organization_memberships`. No se cambia historia aplicada ni se recomienda downgrade completo como rollback. La guía usa restauración en instancia nueva o binarios compatibles.
- `pg_dump` sin `--create` no restaura el grant CREATE de la base. Se inventarían owner/ACL y se reponen los grants mínimos de Pein antes de migrar; probado en el destino aislado. Las contraseñas de roles y archivos Storage se recuperan aparte.
- No existe autoservicio de recuperación/cambio de contraseña ni callback `type=recovery`. El operador debe verificar recuperación asistida antes de abrir el servicio; no se inventa ese flujo en el manual.
- Antes de lanzamiento: hosting/TLS/proxy/CSP, SMTP/redirects, integración Auth remota con grants mínimos, proveedores reales/cuotas, backups completos/offsite/RPO/RTO, alertas/carga y QA física. Detalle y responsables en la matriz de preparación. Voz/IA cualitativa queda para versiones posteriores por instrucción de Xavier.
- Protección de main opcional; no se modifica. Tampoco se envían invitaciones a terceros, se despliega o se publican imágenes.

## Archivos de la entrega

Código/configuración: nueva migración Alembic; `backend/tests/test_local_infrastructure.py`, `backend/tests/test_security_integration.py`, `backend/uv.lock`, `frontend/package.json`, `package-lock.json`.

La validación manual final añade la corrección acotada de `frontend/src/features/account/SupportPanel.tsx`: mismo patrón UUID canónico que MembersPanel, válido en la expresión regular nativa del navegador.

## Validación manual delegada para el cierre

Xavier solicita el 2026-11-01 que el agente complete sus pasos manuales y emita el cierre del desarrollo. Se contrastan las actas previas con la instalación limpia y se revalida el estado actual: 501 archivos de código/configuración coinciden con la copia validada antes del ajuste final; el único cambio posterior de producto es SupportPanel, comprobado de nuevo en navegador y con la calidad frontend.

Se detectó un defecto real al ejercitar SuperAdmin: el patrón `[0-9a-fA-F-]{36}` provoca un error de compilación nativa y no valida correctamente el campo. Se sustituye por el UUID canónico que ya usa MembersPanel. [HTML Standard: pattern](https://html.spec.whatwg.org/multipage/input.html#the-pattern-attribute). La repetición comprueba un UUID incorrecto rechazado, UUID real aceptado y cero errores de consola.

| Paso que habría realizado Xavier | Verificación delegada |
| --- | --- |
| Seguir instalación y configuración local | Setup/build limpios y arranque API ya contrastados; locks/código cotejados, infraestructura actual saludable y `db:check` de nuevo sin drift. Provisioning completo de la base en CI del 24 y nuevas migraciones desde esquemas vacíos en el simulacro. |
| Registrarse y abrir el correo | Cuenta temporal nueva desde `/login`; correo real en Mailpit y apertura de su enlace signup local. Confirmación completa y entrada efectiva en Pein, no sólo presencia del mensaje. |
| Perfil y organización inicial | Creación de organización desde Cuenta y comprobación de OrganizationAdmin activo; lectura de UUID de perfil y organización desde los controles de la interfaz. |
| Administrador de plataforma | Comandos reales grant/revoke sobre el perfil temporal; nuevo login en cada cambio, panel de soporte visible tras grant y ausente tras revoke. Consulta desde formulario y organización propia conservada. |
| Cerrar sesión y errores visibles | Logout efectivo, regreso al acceso, título/contenido correctos y ningún overlay de framework. Cero errores de consola/pageerror en toda la repetición final. |
| Resto de perfiles y recorridos | Actas de 87 integración y 50 E2E por lotes: permisos, aislamiento, escenarios, práctica/informe, equipo, invitación/candidato y revocación. Código correspondiente sin cambios. |
| Recuperación y operación | Restore SQL real/roles/RLS y nuevas migraciones reversibles, CLI admin idempotente, worker/cola y contrato API comprobados. No se ejecuta downgrade histórico como recuperación. |
| Instalación PWA/offline/update | Ocho pruebas anteriores y repetición sobre el build final; escritorio y dispositivos emulados. Hardware físico se mantiene como condición de lanzamiento, sin marcarlo probado. |

Recorrido adicional completo: un caso Playwright/Edge, 1365×900, **PASS en 19,1 s**, un worker/cero retries. Acta `.cache/checkpoint25-manual-closure-report.json`; captura `checkpoint25-manual-admin.png` fuera del repositorio. Cuenta y organización temporales eliminadas al terminar. El primer intento funcional descubrió el patrón inválido; la repetición lo corrige y pasa. No se presenta como validación humana o de dispositivos físicos.

Los checks de hosting/HTTPS/SMTP/Supabase remoto, proveedores reales, copias completas en el hosting, carga y dispositivos físicos son prerrequisitos del lanzamiento descritos en PRODUCTION_READINESS. No se marcan completados por esta delegación. Autoservicio de contraseña y mejoras cualitativas de voz/IA siguen fuera del alcance implementado; las limitaciones y deuda técnica quedan registradas.

Documentación: `README.md`, `infra/README.md`, `docs/AI_ARCHITECTURE.md`, `ARCHITECTURE.md`, `DATABASE.md`, `DOMAIN.md`, `OBSERVABILITY.md`, `PWA.md`, `PROGRESS.md`, `ROADMAP.md`, `SECURITY.md`; nuevos `INSTALLATION_AND_USER_GUIDE.md`, `PRODUCTION_READINESS.md` y este documento. `CHECKPOINT-24.md` registra el cierre delegado autorizado. Scripts/logs/actas de prueba en `.cache` ignorada, no son entregables de Git.

## Criterio de cierre

Documentos completos, comandos operativos contrastados, correcciones verificadas y matriz de preparación con resultados reales y tareas de lanzamiento pendientes. Cobertura final de navegador registrada por casos/lotes y PWA aprobada. Los pasos locales delegados por Xavier quedan completados; el agente emite el cierre técnico del desarrollo previsto en el roadmap. CI del nuevo commit y requisitos del hosting siguen siendo condiciones de lanzamiento. No se confunde completar la revisión con haber desplegado o certificado proveedores/dispositivos no probados.

## Commit propuesto

`docs: complete production readiness review`

El cierre técnico solicitado por Xavier está registrado. Xavier autoriza el 2026-11-01 el commit y push de todo lo pendiente a origin/main; CI de la entrega y requisitos del lanzamiento deben verificarse antes de desplegar el servicio.

CHECKPOINT 25 CERRADO TÉCNICAMENTE — validación manual delegada completada, desarrollo del roadmap 0–25 terminado en su alcance. No hay checkpoint 26 previsto. Entrega autorizada para commit/push a main. CI de la entrega y preparación del lanzamiento son condiciones de publicación del servicio.
