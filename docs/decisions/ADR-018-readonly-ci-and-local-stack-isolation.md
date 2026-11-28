# ADR-018 — CI con permisos mínimos y stack local aislado

Decisión: 2026-10-20, tras el cierre del 23 en `00ad1c3`. Revalidación y commit/publicación autorizados por Xavier el 2026-10-26; resultados remotos por SHA en Pein CI y en el checkpoint.

## Decisión

GitHub Actions orquesta los verificadores existentes sin introducir lógica de negocio o una capa de infraestructura en el dominio. Backend y frontend se verifican por separado; integración/E2E espera a ambos y usa una sola secuencia para los servidores compartidos. El build de contenedor valida el Dockerfile del worker ya existente y no publica a un registro.

Se fijan acciones por SHA completo y herramientas por versión/archivos de proyecto, manteniendo los locks. Los triggers son push a main, pull_request y ejecución manual; no hay filtros de rutas que omitan checks requeridos ni pull_request_target con código ajeno y permisos privilegiados. Token contents:read, credenciales de checkout no persistidas, sin OIDC, entornos productivos, registry logins o secrets del repositorio.

El job de integración crea el stack local Pein en su runner efímero: Auth/PostgreSQL/Storage de Supabase, Redis y worker. Reutiliza provisionado y Alembic; los datos/cuentas/credenciales son de QA local y los proveedores son fake. La limpieza se intenta también al fallar el arranque. No hay una historia de migraciones paralela, reset cloud ni datos de clientes.

Se conserva un worker Playwright sin reintentos. En CI se rechaza test.only, se acota el tiempo total de cada suite y se esperan hasta 15 segundos por aserción reactiva. La primera pasada local detectó estados válidos que llegaron después del límite previo de cinco segundos; se mantienen las condiciones funcionales y los plazos particulares de cada caso. Fuera de CI se conserva la espera previa. La PWA usa su build propio después de la suite de aplicación, preservando la validación de actualizaciones y exclusión de datos privados. No se añaden screenshots/traces/artifacts automáticos que puedan conservar credenciales o datos; la consola contiene los resultados existentes.

## Consecuencias y validación

Los cambios se concentran en orquestación, configuración de tests y documentación. Se incluye una línea de CSS para corregir un desbordamiento real del contador móvil reproducido en Linux, manteniendo la aserción geométrica estricta. No se modifican reglas de negocio para acomodar CI. Las caches contienen descargas de paquetes públicos y se vinculan a los locks. La imagen de producción del worker mantiene usuario no root y capas de dependencias sin desarrollo.

La revisión estática usa actionlint oficial con checksum comprobado; además se ejecutan los comandos locales y se prueba el backend en Linux dentro de un contenedor temporal. La validación local Windows/Edge y Linux del worker/backend no equivale a haber ejecutado el runner GitHub-hosted Ubuntu. Los resultados del primer run remoto y de sus correcciones se registran en el checkpoint; no se simula un estado verde de GitHub.

El primer run Ubuntu del 2026-10-26 detecta dos incompatibilidades de la instrumentación: uv.exe fijo en el fixture SDR y getUserMedia no soportado por el headless shell. Se adopta la resolución de uv del task runner y se fija PEIN_E2E_CHANNEL=chromium. La comparación aislada con los navegadores de Playwright 1.63.0 reproduce el fallo del shell y confirma captura nativa en Chromium completo. Se mantienen aserciones, fixtures reales de API y ausencia de reintentos; el resultado anterior no se considera una validación remota completa. [CI/CD](../CI_CD.md) describe la reproducción y fuentes.

No se modifica protección de ramas ni se activa publicación/despliegue. La operación productiva, accesibilidad/dispositivos físicos, capacidad real, pendientes de advisors y manual completo permanecen en el 25. [CI/CD](../CI_CD.md) recoge versiones, fuentes y comandos; [Checkpoint 24](../checkpoints/CHECKPOINT-24.md) conserva el resultado verificable.
