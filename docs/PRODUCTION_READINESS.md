# Pein — Revisión de preparación para producción

Revisión y cierre técnico: 2026-10-31/2026-11-01. Checkpoint 25, último del roadmap original, cerrado tras la validación manual delegada solicitada por Xavier. Desarrollo de los checkpoints 0–25 completado en su alcance. Base publicada: `474acc4`; commit/push de la entrega 25 autorizados por Xavier el 2026-11-01 para origin/main. CI de la entrega debe aprobarse antes de desplegar. No se ha desplegado ni publicado automáticamente.

## Dictamen y alcance

La revisión entrega una guía operativa y verifica el producto en el entorno local de prueba. Completar este checkpoint no certifica un hosting, SLA, proveedor IA o dispositivo físico que no se haya probado. El lanzamiento público queda condicionado a las comprobaciones de entorno de la sección final. No hay checkpoint 26 previsto; el despliegue y cualquier ampliación requieren su propio alcance aprobado.

La [guía de instalación, uso y administración](INSTALLATION_AND_USER_GUIDE.md) distingue servidor, usuario PWA, administrador de organización y administrador de plataforma. Incluye los límites reales de recuperación de contraseña y la preparación remota, sin presentar herramientas exclusivas de desarrollo como instaladores cloud.

Validación manual delegada de cierre (2026-11-01): registro con apertura real del enlace Mailpit, login/logout, creación de organización/OrganizationAdmin y grant/consulta/revoke SuperAdmin desde la interfaz, con eliminación de las cuentas temporales. Esa pasada descubre y corrige el patrón UUID inválido de SupportPanel; la repetición pasa (19,1 s), incluido rechazo nativo de UUID incorrecto y cero errores de consola. Se repiten lint/tipos, 62 pruebas frontend y build (64 recursos/910,09 KiB), y ocho PWA sobre ese build (1,6 min), todo PASS. Acta y límites en CHECKPOINT-25; no hay cambio en dominio/backend ni nueva funcionalidad de administración.

## Arquitectura y datos

- Monolito modular FastAPI con dominio, aplicación, adaptadores y composición explícita; frontend React por funcionalidades. Los ports aíslan SQL, Auth, cola, LLM y voz. Las llamadas externas se realizan fuera de la transacción de negocio, con leases/revisión antes de confirmar.
- Revisión estática: 39 archivos de dominio sin FastAPI/Pydantic/SQLAlchemy/Redis/SDKs externos; 54 de aplicación sin imports de transporte, infraestructura, ORM o cola. Tres módulos usan esquemas Pydantic de validación de respuestas IA; es una dependencia de validación explícita, documentada en [ARCHITECTURE](ARCHITECTURE.md), no un dominio dependiente del proveedor.
- SRP separa casos de uso, proyecciones, persistencia y adaptadores; DIP/ISP mantienen ports por capacidad. Fakes y adaptadores compatibles satisfacen los mismos contratos probados. Esta revisión verifica esas decisiones y sus pruebas; no atribuye una certificación abstracta de SOLID a cada posible cambio futuro.
- Alembic es la única historia canónica: head `c7e8b4d2a190`. 34 tablas de negocio, 31 con RLS + FORCE RLS y tres catálogos RBAC de sólo lectura. `pein` no se expone mediante Data API. Roles runtime/migrator/worker distintos, sin BYPASSRLS, superusuario o herencia privilegiada.
- La migración nueva fija `search_path = pg_catalog, pg_temp` en cinco guards invoker. Las referencias de negocio ya usan `pein.*`; no cambia cuerpos, grants ni política de acceso. El esquema temporal explícito al final evita precedencia implícita. Downgrade sólo restablece la configuración anterior de esas cinco funciones.

## Seguridad y dependencias

Los controles del [checkpoint 22](checkpoints/CHECKPOINT-22.md) y las pruebas posteriores cubren JWT/sesión revocada, IDOR/cross-tenant, RLS, roles, límites compartidos Redis, CORS, entradas JSON, tokens de invitación, Storage privado y ausencia de caché privada. Se conserva `no-store` en API y límites de frame/cola WebSocket. Los providers no reciben acceso SQL ni pueden publicar escenarios.

Auditoría adicional del 25, consultada el 31 de octubre:

| Componente | Resultado/acción |
| --- | --- |
| Zod | `4.5.4` → `4.6.7`; aviso de agotamiento de memoria con colecciones sobredimensionadas. |
| Vite | `7.3.6` → `7.3.7`; parches de servidor dev/editor. No exponer Vite dev/preview como hosting. |
| Vitest | `4.1.11` → `4.1.12`; parche compatible y actualización de su árbol transitivo. |
| Transitivos npm | Parches compatibles de `fast-uri` y `serialize-javascript`, sin `audit fix --force`. |
| Python certifi | `2026.7.22` → `2026.10.23` en `uv.lock`, por retirada de certificados de confianza afectados. Rehacer imágenes que contengan el lock anterior. |
| npm de producción (`audit --omit=dev`) | 0 avisos. |
| Python instalado (`pip-audit`) | 0 vulnerabilidades conocidas después del parche. |
| npm completo | 23 avisos: 2 bajos, 21 moderados; 0 altos/críticos. Son herramientas de desarrollo y sus dependientes. |

Los 23 avisos restantes se propagan desde `glob`, `minimatch` y `deepmerge` por las cadenas ESLint/Workbox/OpenAPI. `npm audit` propone cambios mayores/downgrades del tooling; no se aplican sin comprobar compatibilidad. No se suprimen ni se declaran solucionados. Ejecutar builds sólo sobre fuentes confiables, con token CI de lectura y sin secretos de producción; no publicar `node_modules` ni herramientas dev. Revisar de nuevo al actualizar esas cadenas. Fuentes de auditoría: [glob](https://github.com/isaacs/node-glob/security/advisories/GHSA-3g3m-2fjr-6pw4), [minimatch](https://github.com/advisories/GHSA-g3hv-75wg-m249), [deepmerge](https://github.com/advisories/GHSA-gcqx-w48m-w2h4), [Zod](https://github.com/advisories/GHSA-mrhx-c7xc-m3w5), [Vite](https://github.com/advisories/GHSA-587h-7wmj-h5pm), [certifi](https://github.com/certifi/python-certifi/releases/tag/2026.10.19). Los recuentos corresponden a la consulta, no son una garantía permanente.

Supabase Advisors: **0 ERROR, 166 WARN**, frente a 171 anteriores. Eliminados los cinco `function_search_path_mutable`; permanecen 134 `auth_rls_initplan` y 32 `multiple_permissive_policies`. Son recomendaciones de rendimiento que requieren planes/carga representativos. No se amplían permisos ni se reescriben 166 políticas para silenciar el informe. El contexto SQL sigue siendo LOCAL a cada transacción y se comprueba su limpieza al reutilizar conexiones.

La [documentación oficial del advisor](https://supabase.com/docs/guides/database/database-linter?lint=0011_function_search_path_mutable) recomienda fijar el path y cualificar referencias. El [changelog Supabase](https://supabase.com/changelog) consultado el 31-10 advierte sobre tzdata en ciertas versiones PostgreSQL para Vancouver/Casablanca/Edmonton. El stack local PG 17.6.1.167 se mantiene reproducible; planificar parche probado del servidor productivo antes del lanzamiento. Los instantes de la aplicación son UTC; no se afirma haber actualizado el motor local ni certificado todas las zonas horarias.

## Copias y recuperación

Simulacro SQL realizado sobre una copia de desarrollo; **no** sobre el servicio de trabajo:

| Comprobación | Evidencia |
| --- | --- |
| Origen/destino | `supabase_db_pein-local` → `pein-cp25-restore-20261031`, misma imagen PostgreSQL 17.6.1.167. |
| Aislamiento | Destino con `--network none`, cero puertos publicados y datos temporales independientes. |
| Copia | `pg_dump --format=custom` completo + `pg_dumpall --roles-only --no-role-passwords`. Archivo SQL de roles revisado para no recrear roles base ya presentes. |
| Restauración | `pg_restore --clean --if-exists --exit-on-error` únicamente en el destino aislado. Finaliza sin errores. |
| Comparación | Coinciden recuentos de las 34 tablas, usuarios Auth, head Alembic, extensiones, RLS/FORCE RLS, atributos de roles y configuración de guards. |
| Privilegios | `SET ROLE pein_runtime` sin contexto de tenant devuelve cero organizaciones tras recuperar. |
| Medida | Archivo 1.232.125 bytes; copia/restauración/comparación 10,25 s en este pequeño conjunto local. No es RTO productivo. |

Acta local ignorada: `.cache/checkpoint25-restore/report.json`, con huella SHA256. Al terminar se retiran el contenedor, su credencial temporal y el dump privado; se conservan actas/manifiestos sin añadirlos a Git. No se prueba login de un servidor Auth completo restaurado ni continuidad de tráfico cloud con este simulacro; eso requiere staging y servicios coordinados.

La prueba adicional de migración detecta que el dump sin `--create` no recupera el grant CREATE sobre la base. Se repone la provisión mínima para migrator y se documenta inventariar/restaurar owner/ACL de la base por separado; roles y ACL de tablas no sustituyen esos grants. En el mismo destino aislado se comprueban downgrade/re-upgrade de `c7e8b4d2a190` y la historia completa de upgrades sobre `pein`/`pein_meta` vacíos: head correcto, 34 tablas, 31 FORCE RLS y `alembic check` sin drift. Acta: `.cache/checkpoint25-migrations-report.json`.

Hallazgo histórico: `alembic downgrade base` falla al eliminar `organization_memberships` porque las políticas `organization_read`/`user_read` dependen de ella. No se modifica una revisión aplicada ni se presenta como rollback soportado. El procedimiento operativo usa binarios compatibles o restauración en una instancia nueva; corregir y ensayar reversión completa sería un trabajo separado si se exige esa capacidad. La reversión acotada del cambio nuevo sí se prueba con éxito.

El SQL contiene metadatos de Storage, **no los archivos**; tampoco las contraseñas de roles excluidas. Respaldar objetos/S3 y secretos por separado, cifrados y fuera del host. La voz actual no conserva audio. No se declara verificada la recuperación de un backend de objetos productivo aún no elegido. La [guía oficial de backups Supabase](https://supabase.com/docs/guides/platform/backups) explica esa separación y el [manual pg_dump](https://www.postgresql.org/docs/17/app-pgdump.html) su alcance. Definir RPO/RTO, retención, propietario y repetición de simulacros con datos representativos.

## Salud, observabilidad, rendimiento y escala

`/health` indica que el proceso vive; `/ready` comprueba DB/Redis con esperas acotadas. No demuestra por sí solo correo, proveedor IA o flujo de usuario. El worker dispone de round trip de cola/heartbeat y recuperación de jobs mediante estado SQL durable; máximo de tres intentos y leases, sin duplicar resultados. Supervisar también antigüedad/volumen de jobs y fallos permanentes.

Logs estructurados sin cuerpos/tokens; correlación HTTP/WS/IA/jobs y métricas del proceso. `ai_runs` conserva metadatos privados con consulta/paginación/rango y permiso `audit.read`; el endpoint de plataforma exige `platform.support`. El buffer es acotado y puede perder metadatos durante fallos: no sustituye una auditoría duradera o agregador externo. Configurar colector, retención y alertas en el hosting. Poda SQL explícita por organización y lotes, con mínimo de 30 días. [OBSERVABILITY](OBSERVABILITY.md) contiene los detalles.

La medición del 23 redujo consultas de perfil de 16 a 6 y su mediana local de 79,17 a 63,90 ms (cinco muestras); no demuestra capacidad ni p95 productivo. Cada proceso API tiene pool de cinco conexiones y hasta cinco adicionales, timeout de tres segundos; dimensionar el total junto a workers, migraciones y límite PostgreSQL. Concurrencia LLM predeterminada cuatro y voz cuatro por proceso: aumentar réplicas multiplica ese consumo, aunque Redis comparta límites de solicitudes. Probar cuotas/coste/latencia del proveedor y carga de WebSocket antes de escalar.

No se ha ejecutado una prueba de estrés de una flota ni fijado un SLA. El primer despliegue debe medir usuarios concurrentes, duración de llamada, p95, conexiones DB, lag del worker y límites de proveedor. Evitar caché privada y optimizaciones RLS sin demostrar su necesidad y volver a probar aislamiento.

## Instalación limpia, QA, accesibilidad y PWA

La CI del checkpoint 24 parte de checkout limpio Linux, instala locks, crea infraestructura nueva, provisiona roles y aplica toda la historia Alembic. La ejecución [40310724830](https://github.com/xavimorenoo/Formacion-y-evaluacion-de-comerciales-SDRs/actions/runs/40310724830), sobre `474acc4`, tiene cuatro jobs aprobados: backend 420, frontend 62, integración 86, E2E 50 y PWA 8. Se reconsultó su estado el 31-10. Esa prueba corresponde a la base, no se presenta como CI remota del 25; su resultado debe consultarse por el SHA de esta entrega.

Para el 25 se repite instalación de dependencias en una copia sin `.env`, `.venv`, herramientas locales ni `node_modules`, con los locks finales: npm 11.19.1/Python 3.12.14, setup y build PASS. En Windows se usa `UV_LINK_MODE=copy` y una carpeta Python administrada nueva para evitar enlaces OneDrive previos; no se presentan los intentos de setup fallidos como aprobados. Se comprueba coincidencia de locks, ausencia de credenciales, import/arranque de la API y `/health` 200 en puerto temporal, modo test sin infraestructura: prueba el entrypoint de la guía, no Auth remoto. Se usan cachés de paquetes, igual que CI; no se simula un equipo sin conexión.

El nuevo head se aplica y se comprueba en la base local y sobre esquemas de negocio vacíos en recuperación aislada. No se resetea el stack de trabajo. La prueba de provisioning completo de Supabase nuevo es la CI de la base; la validación local adicional cubre los cambios del 25 y debe repetirse en la CI de su futuro commit. Las suites locales aisladas usan Python 3.12.10, admitido por el requisito 3.12; setup limpio y CI usan 3.12.14. Se ejercitan además los comandos reales de grant/revoke SuperAdmin con cuentas temporales, idempotencia y auditoría, sin otorgar acceso de negocio a una organización ajena.

Verificaciones locales finales y resultados detallados: [CHECKPOINT-25](checkpoints/CHECKPOINT-25.md). Incluyen lint/formato/tipos, pruebas backend/frontend, esquema, dependencias, roles, flujos de práctica/selección y PWA. El manual se contrasta con código de rutas/permisos y recorridos de cuentas reales de prueba; no contiene credenciales.

Resultados finales: 420 backend, 62 frontend, 87 integración, ocho PWA de producción PASS; 50 casos E2E de aplicación cubiertos con PASS por lotes. En Windows, el comando completo alcanza los veinte minutos globales con 46 casos aprobados/cuatro sin iniciar y termina con código 1; los cuatro restantes pasan aparte (3,4 min), conservando timeout/assertions/cero retries. No se declara ese comando como una ejecución completa verde ni se cambia el workflow. Un fallo inicial del editor no se reproduce en sus dos repeticiones aisladas ni en la pasada posterior; su causa no se afirma resuelta. La CI del nuevo commit sigue siendo condición de release, además de los requisitos de entorno.

La QA de navegador usa Playwright del repositorio y Edge/Chromium, escritorio y emulación Android/iPhone/tablet. El Browser plugin no está disponible; no se instala otro framework. Se comprueban navegación, formularios y teclado, layout sin desbordamiento, login/roles, desconexión/actualización y ausencia de caché privada. Las comprobaciones automatizadas y revisiones previas de teclado no constituyen una auditoría WCAG completa: quedan lector de pantalla, zoom/contraste con necesidades reales y dispositivos físicos Safari/iOS/Android. Voz fake verifica transporte/estados/fallback, no naturalidad ni compatibilidad de un STT/TTS real. Las mejoras cualitativas de voz/IA están aplazadas expresamente por Xavier.

## Condiciones antes del lanzamiento público

| Pendiente | Responsable y evidencia de salida |
| --- | --- |
| Hosting, dominio, HTTPS, proxy HTTP/WS y headers | Operador: staging con URL final, rutas SPA/API, CORS exacto, CSP, política de caché y DB/Redis/Studio fuera del acceso público. |
| Supabase remoto y mantenimiento PG | Operador: comprobar grants mínimos Auth, migraciones desde cero y restauración compatible; versión con parches/tzdata revisados, credenciales distintas y rotadas. |
| Correo y recuperación de cuenta | Operador/producto: SMTP y redirects reales; procedimiento de recuperación asistida verificado. No hay autoservicio de contraseña en esta versión. |
| Proveedores reales LLM/STT/TTS | Operador/producto: endpoint/modelo/secretos/cuota, contrato estructurado y smoke con datos de prueba autorizado. No cambiar silenciosamente de error a fake. |
| Backups completos | Operador: cifrado/offsite/retención/RPO/RTO; simulacro con Auth operativo, objetos si se usan y secretos restablecidos. |
| Alertas y capacidad | Operador: agregación, readiness y jobs, presupuestos, límites de conexiones y ensayo de carga con objetivos acordados. |
| Dispositivos/accesibilidad | QA: Safari/WebKit, instalación/update en iOS/Android físicos, micrófono/audio y lector de pantalla/zoom/teclado según público objetivo. |
| Gestión de datos | Responsable del servicio: retención de conversaciones/auditoría y soporte; información a usuarios/proveedores acorde con su operación. Esta revisión no certifica cumplimiento legal. |
| Release del 25 | Cierre técnico completado; Xavier autoriza commit/push a main el 2026-11-01. Verificar CI del nuevo commit y requisitos del entorno antes de desplegar. |

La protección de `main` es una mejora opcional de gobierno: la API devolvió `protected:false` y las rulesets no pudieron consultarse (403). No se cambian políticas por esta revisión. El workflow continúa con token de lectura y sin deploy/publicación automática. No se oculta ese límite ni se bloquea el cierre técnico del 24 por una opción no exigida por su checklist.
