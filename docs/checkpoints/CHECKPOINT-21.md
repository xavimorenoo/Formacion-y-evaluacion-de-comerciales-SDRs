# Checkpoint 21 — PWA production readiness

Fecha de entrega: 2026-10-19. Implementado y verificado técnicamente. Xavier autoriza el cierre y el inicio del 22 tras verificación propia del agente el 2026-10-19. El 20 fue validado manualmente y cerrado en `aed2062` el 2026-10-16; Xavier autorizó comenzar el 21. Se cierra con el commit propuesto más abajo; sin despliegue. La aprobación no implica pruebas físicas de Safari/iOS/Android.

## Entrega

Página pública **Instalar y conexión**, accesible desde login, Cuenta y Estado. Desde Cuenta y el aviso offline, la ayuda abre otra pestaña para conservar sesión y trabajo en memoria. Instrucciones iPhone/iPad, Android y ordenador; instalación nativa cuando el navegador la ofrece, detección de standalone, solicitud de un uso y fallos recuperables. Identidad estable en el manifest y recursos públicos precacheados.

Registro permanente separado del aviso. Actualización manual o comprobación horaria, confirmación antes de recargar, consentimiento por pestaña/URL con caducidad y sin recarga automática de otras pestañas. Las llamadas ordinarias y de candidatos aplazan instalación/actualización. Avisos duplicados suprimidos en las páginas de ayuda.

Fallback público ante fallo real de red al arrancar, también sin conexión, con consulta de configuración pública de acceso limitada a diez segundos y reintento explícito. Una indicación offline falsa no bloquea el acceso. Desconectarse durante el uso conserva la sesión y el árbol de trabajo en memoria. Mutaciones sin cola offline ni replay al reconectar. La caché sólo contiene recursos públicos; API/Auth/Storage/audio quedan fuera y sus rutas no reciben el HTML de fallback.

Mobile UX: viewport con safe areas, altura dinámica de llamada, fuentes de formulario móviles de 16 px y controles PWA de al menos 44 px. El contador de caracteres queda dentro del textarea y los estilos PWA se cargan después de los generales. Guía específica de build, instalación, actualización y requisitos del hosting en [PWA](../PWA.md). La guía general de instalación/uso/admin permanece en el 25.

## Arquitectura

Cambios en infraestructura/presentación del frontend y sus pruebas. `PwaProvider`, contexto, política de rutas y adaptadores de navegador separados de avisos/páginas; sin dependencias nuevas ni cambios de dominio/backend. [ADR-015](../decisions/ADR-015-controlled-pwa-updates-and-public-offline-shell.md). Continúan head `975d1408d700` y 33 tablas totales: 30 con RLS forzada y tres catálogos RBAC estáticos de sólo lectura para runtime.

## Verificación

| Comprobación | Resultado |
| --- | --- |
| Lifecycle y mutación offline | PASS; 13 casos nuevos incluidos en la suite frontend |
| Lint/formato/tipos | PASS; mypy 289 fuentes, TypeScript y ESLint |
| Build PWA | PASS; 64 recursos / 905,78 KiB |
| E2E producción escritorio, móvil y tablet | PASS; 8/8 en 2,0 min el 2026-10-19 sobre el build final |
| Regresión E2E existente | PASS; 20/20 en 7,6 min, ejecutada el 2026-10-16 |
| `npm run check` final | PASS; 376 backend, 62 frontend y build |
| Último ajuste de QA | PASS; formato, ESLint y TypeScript tras añadir tablet y observación de consola en la pestaña de ayuda |
| Inventario y enlaces | PASS; 14 creados, 24 modificados, once documentos |

Primeros tests detectaron avisos duplicados en ayuda; se suprimen allí. Se corrigieron dos opciones `exact` de Testing Library. La primera prueba de producción detectó un arranque con indicación de red pero fetch fallido: ahora el acceso muestra el fallback ante el fallo real y tiene deadline. El WebSocket del preview fue rechazado por origen; la configuración de pruebas permite explícitamente 4173 y 5173, sin ampliar los valores por defecto del backend.

La revisión visual detectó el contador sobre el botón de voz; se colocó dentro del textarea y se añadió una aserción geométrica en E2E. Las hojas PWA se cargan después de los estilos generales para aplicar altura dinámica/safe areas. Se verifican también una indicación offline falsa con acceso real disponible y el consentimiento caducado por reloj aunque una pestaña suspendida retrase sus timers. La ayuda pública estaba inicialmente enlazada en la misma pestaña desde Cuenta: se corrigió para no desmontar la sesión en memoria, y el E2E final demuestra que permite iniciar y continuar una llamada desde la pestaña original.

## QA del frontend

Recorrido: ayuda de instalación → worker activo → navegación profunda offline → fallback público → recuperación y login. Actualización: Cuenta → ayuda en nueva pestaña → iniciar llamada en la pestaña original con la sesión conservada → borrador sin enviar → la ayuda detecta worker pendiente → confirmación y nueva versión sólo en esa pestaña → llamada mantiene URL/borrador y puede enviar otro turno.

Browser plugin no disponible; Playwright existente con Edge, build de producción en `http://127.0.0.1:4173`, API local en 8000 y proveedores fake. Escritorio 1365×900, Pixel 7 (393×800), iPhone 13 (390×664) e iPad Mini (768×1024) emulados en Chromium, más orientación horizontal de ayuda móvil/tablet. No hay WebKit ni dispositivos físicos disponibles para certificar instalación/suspensión/teclado/safe areas reales.

| Comprobación renderizada | Resultado |
| --- | --- |
| Identidad/URL y contenido | PASS; instalación, fallback y llamada real con turnos |
| Overlay | PASS; sin overlay de framework |
| Consola | PASS en llamada y pestaña de ayuda/actualización; sin excepciones JS. Los fallos de red provocados en el caso offline son esperados |
| Capturas/responsive | PASS; diecinueve capturas finales inspeccionadas, orientación horizontal móvil/tablet y sin overflow global. Contadores dentro del textarea |
| Interacciones | PASS; ayuda desde Cuenta conserva sesión, worker real, confirmación, pestañas, borrador conservado, turno posterior y recuperación del acceso |

Capturas finales fuera de Git en `C:/Users/<usuario>/AppData/Local/Temp/pein-checkpoint21-20261019`, prefijo `checkpoint-21-`. La regresión existente del 2026-10-16 cubre benchmarks, texto, voz, selección, biblioteca y shell; el ajuste posterior de enlaces de ayuda y tablet queda cubierto por los ocho E2E de producción del 2026-10-19. Los casos usan worker generado real; sólo cambian temporalmente HTML y revisión del worker compilados para representar la segunda release, con restauración en `finally`.

## Comandos

Para el recorrido manual sobre producción local, seguir los tres terminales de [PWA](../PWA.md). El origen 4173 debe estar permitido en el backend para llamadas WebSocket.

```powershell
npm run check
$env:PEIN_E2E_CHANNEL = 'msedge'
npm run test:pwa
npm run test:e2e -- benchmarks.spec.ts text-simulation.spec.ts voice-simulation.spec.ts hiring.spec.ts learning-library.spec.ts shell-pwa.spec.ts
git diff --check
```

## Validación manual

- [ ] Abrir `/install` desde acceso, Cuenta y Estado. Desde Cuenta y el aviso offline, comprobar que abre otra pestaña y conserva la sesión original. Revisar instrucciones, foco, scroll y controles en escritorio/móvil/tablet.
- [ ] Instalar desde Chrome/Edge compatible y abrir en standalone. Cancelar la solicitud nativa también permite seguir usando la web.
- [ ] En iPhone/iPad físico con Safari y HTTPS accesible, instalar desde Compartir y comprobar icono, standalone, safe areas, teclado y regreso tras suspensión.
- [ ] En Android físico con HTTPS, instalar y revisar navegación, teclado, orientación y regreso tras suspensión.
- [ ] Tras una primera visita online, cerrar/abrir sin red en URL de app: sólo ayuda pública; API y datos privados no aparecen desde disco.
- [ ] Recuperar red y pulsar **Volver a intentar**; iniciar sesión y continuar. La aplicación no promete una sesión persistente.
- [ ] Durante una sesión, desconectar y reconectar: conservar estado en memoria y revisar fallos/reintentos, sin envío automático de acciones fallidas.
- [ ] Con dos pestañas y una release nueva en un entorno controlado, cancelar actualización conserva el trabajo. Aceptarla recarga sólo la pestaña que consintió.
- [ ] Mantener una llamada ordinaria y una de candidato durante actualización de otra pestaña: sin aviso ni recarga en llamadas. Volver a una pantalla segura permite actualizar.
- [ ] Revisar Cache Storage: sólo recursos públicos. Revisar en el hosting real HTTPS, revalidación de HTML/worker/manifest, API `no-store`, proxy WebSocket y retención de assets anteriores.

## Límites

La entrega técnica y la emulación no equivalen a certificación física iOS/Android ni despliegue productivo. Un primer acceso sin red o caché expulsada puede fallar. El hosting debe conservar assets antiguos para pestañas abiertas; el test de segunda release no sustituye una prueba del pipeline del hosting elegido. Sesiones/datos sólo en memoria; sin modo de trabajo offline con sincronización de negocio. No cambia voz/IA ni comienza la auditoría del 22.

## Inventario exacto

14 archivos creados y 24 modificados respecto a `aed2062`. Sin dependencias nuevas; logs, capturas y auxiliares de QA fuera de Git.

### Creados

- `docs/PWA.md`
- `docs/checkpoints/CHECKPOINT-21.md`
- `docs/decisions/ADR-015-controlled-pwa-updates-and-public-offline-shell.md`
- `frontend/e2e/pwa-production.spec.ts`
- `frontend/playwright.pwa.config.ts`
- `frontend/src/app/query-client.test.ts`
- `frontend/src/shared/pwa/InstallPage.tsx`
- `frontend/src/shared/pwa/OfflinePage.tsx`
- `frontend/src/shared/pwa/PwaProvider.test.tsx`
- `frontend/src/shared/pwa/PwaProvider.tsx`
- `frontend/src/shared/pwa/context.ts`
- `frontend/src/shared/pwa/platform.ts`
- `frontend/src/shared/pwa/pwa.css`
- `frontend/src/test/pwa-register.ts`

### Modificados

- `README.md`
- `docs/AI_ARCHITECTURE.md`
- `docs/ARCHITECTURE.md`
- `docs/DATABASE.md`
- `docs/DOMAIN.md`
- `docs/PROGRESS.md`
- `docs/ROADMAP.md`
- `docs/SECURITY.md`
- `frontend/index.html`
- `frontend/package.json`
- `frontend/playwright.config.ts`
- `frontend/src/app/RootFrame.tsx`
- `frontend/src/app/layout/AccessFrame.tsx`
- `frontend/src/app/query-client.ts`
- `frontend/src/app/router.tsx`
- `frontend/src/features/account/AccountPage.tsx`
- `frontend/src/features/auth/AuthLayout.tsx`
- `frontend/src/main.tsx`
- `frontend/src/pages/StatusPage.tsx`
- `frontend/src/shared/pwa/PwaPrompt.tsx`
- `frontend/tsconfig.json`
- `frontend/vite.config.ts`
- `frontend/vitest.config.ts`
- `package.json`

## Commit propuesto y cierre

```text
feat(pwa): harden mobile and offline experience
```

Xavier autoriza expresamente que el agente valide el funcionamiento/desarrollo, cierre el checkpoint y comience el 22. Revisados los resultados de `npm run check`, ocho E2E de producción, veinte recorridos de regresión y el inventario/diff: correctos. No se modificó código después de esa verificación; sólo se registra la autorización de cierre. Las comprobaciones físicas sin ejecutar continúan documentadas como límites, sin declararlas realizadas.

CHECKPOINT 21 COMPLETADO — cierre aprobado por Xavier.

Nota de inventario del Checkpoint 22 (2026-10-19): se corrige el conteo de RLS para distinguir tablas de datos y catálogos RBAC estáticos. No cambia la entrega ni su aprobación histórica; la comprobación real queda en [la auditoría de seguridad](../SECURITY_AUDIT.md).
