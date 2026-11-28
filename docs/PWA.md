# Pein como PWA

Checkpoint 21, 2026-10-19; integrado en la revisión final del 25. Esta guía cubre instalación PWA, actualización, caché y recuperación de conexión. La [guía completa de instalación del servidor, usuarios y administración](INSTALLATION_AND_USER_GUIDE.md) y la [revisión de preparación](PRODUCTION_READINESS.md) distinguen las pruebas realizadas de los pendientes de lanzamiento.

## Instalar

Abre **Instalar Pein y ayuda de conexión** desde el acceso, **Instalar y conexión (nueva pestaña)** desde Cuenta o `/install`. Desde Cuenta y el aviso de desconexión, la ayuda abre otra pestaña para conservar la sesión y el trabajo de la pestaña original. No requiere iniciar sesión y contiene instrucciones para iPhone/iPad, Android y ordenador. Si el navegador entrega una solicitud de instalación, el botón **Instalar Pein** abre su confirmación nativa. La solicitud se consume una sola vez; cancelarla permite seguir trabajando en la web.

En iPhone/iPad: Safari → menú de página/Compartir → Añadir a la pantalla de inicio → Abrir como app web, si aparece → Añadir. Los nombres y la posición del menú varían según versión/configuración. [Instrucciones de Apple](https://support.apple.com/guide/iphone/open-as-web-app-iphea86e5236/ios).

En Chrome/Edge de Android o escritorio, usa el botón de instalación cuando aparezca o la opción correspondiente del menú del navegador. La disponibilidad depende del navegador y sus políticas. Instalar no crea una sesión permanente: Pein conserva su sesión sólo en memoria.

Producción necesita HTTPS, un certificado válido y una dirección accesible desde el dispositivo. El loopback local de desarrollo es una excepción para comprobar service workers; una dirección HTTP de la LAN no sustituye una instalación HTTPS en un teléfono.

## Actualizar

Pein busca versiones nuevas durante el registro y, con la página visible y red disponible, cada hora o al recuperar foco/conexión cuando se ha cumplido ese intervalo. En `/install`, **Buscar actualizaciones** permite comprobarlo manualmente. La comprobación no activa el worker pendiente.

**Actualizar** o **Aplicar actualización** pide confirmación: guarda tus borradores y termina las llamadas de esa pestaña antes de aceptar. La recarga cierra la sesión de esa pestaña. Cancelar conserva el trabajo actual. Cerrar el aviso lo aplaza durante esa sesión; la ayuda de instalación sigue ofreciendo la actualización.

El registro permanece montado durante llamadas ordinarias y de candidatos, pero esas rutas no muestran avisos de instalación/actualización ni permiten activar desde ellas. Si otra pestaña activa la nueva versión, las demás no se recargan automáticamente. La pestaña que consintió sólo recarga si conserva la misma URL, sigue conectada y no está en una llamada. El consentimiento se consume al cambiar el controlador o caduca a los quince segundos. Si falla, hay un mensaje para reintentar.

## Sin conexión

Tras una primera visita y la preparación del worker, la estructura pública puede abrirse sin red. Un arranque sin conexión muestra `/offline` o la misma ayuda sobre la URL solicitada, sin inicializar datos de la organización. Si el navegador dice que hay red pero falla la conexión de arranque, el acceso muestra igualmente esta ayuda. La consulta de configuración pública del acceso tiene un límite de diez segundos. Una indicación offline del navegador no bloquea por sí sola esa comprobación.

**Volver a intentar** recarga explícitamente la página. Al recuperar red, vuelve a iniciar sesión. Una desconexión durante el uso no desmonta la sesión, el borrador o la llamada; muestra un aviso o los controles de reconexión de la llamada existente. La indicación del dispositivo es orientativa y no garantiza acceso al servidor. [Limitaciones de `navigator.onLine`](https://developer.mozilla.org/en-US/docs/Web/API/Navigator/onLine).

No se puede iniciar sesión, practicar ni consultar datos nuevos de la organización sin red. Las acciones que fallen no se encolan para enviarse automáticamente al reconectar. Una solicitud ya aceptada por el servidor y sus trabajos duraderos pueden continuar; esto no es una cola offline del navegador. Una primera visita sin conexión, o la expulsión de caché por el sistema, no garantiza un arranque offline.

## Qué conserva la caché

Sólo recursos públicos generados en el build: HTML de entrada, JavaScript, CSS, fuentes, manifest e iconos. Workbox usa el identificador `pein-public`, precache explícito, limpieza de entradas obsoletas y ninguna estrategia de runtime caching. No hay Background Sync, persistencia de consultas/mutaciones ni caché de audio.

API, Auth, respuestas de organizaciones, informes, transcript, audio y credenciales quedan fuera del worker. El fallback de navegación excluye `/api`, `/v1`, `/auth`, `/rest`, `/storage`, `/functions` y `/graphql`, tanto la raíz como sus descendientes. Las peticiones API existentes usan `no-store`. Consultas y sesiones siguen en memoria; la mutación de React Query falla con la red y no queda pausada esperando reconexión.

Un administrador puede inspeccionar Application → Cache Storage en las herramientas de desarrollo: sólo debe encontrar recursos estáticos públicos. No borres todos los datos del navegador como rutina de actualización.

## Arranque local del build de producción

Desde la raíz, con infraestructura preparada:

```powershell
npm run dev:infra
npm run build
```

Terminal backend (incluir el origen de preview para el WebSocket):

```powershell
$env:PEIN_CORS_ORIGINS = '["http://127.0.0.1:4173","http://127.0.0.1:5173"]'
npm run dev:backend
```

Otra terminal:

```powershell
npm run preview --workspace frontend -- --host 127.0.0.1 --port 4173 --strictPort
```

Abrir `http://127.0.0.1:4173/install`. Preview usa el mismo proxy local `/api` HTTP/WebSocket del proyecto. Para validar una instalación física, usar un entorno HTTPS accesible desde el dispositivo; preview no es el servidor de producción.

## Requisitos del hosting

- Servir el build completo de `frontend/dist` desde un origen HTTPS estable. El manifest identifica la app con `/` y alcance `/`.
- Servir `index.html`, `sw.js` y `manifest.webmanifest` con revalidación (`Cache-Control: no-cache`). No aplicarles una política immutable de larga duración.
- Los assets con hash pueden usar `public, max-age=31536000, immutable`. Conservar los assets de versiones anteriores mientras existan pestañas con esas versiones, incluidos imports diferidos. No eliminar todos los assets antiguos en cada publicación.
- Publicar assets antes de exponer el nuevo HTML/worker y conservar la ruta `/sw.js`. El worker debe recibir JavaScript, nunca la página SPA ni una redirección al login.
- El fallback del servidor debe limitarse a las rutas de la aplicación. `/api` debe conservar los estados/respuestas del backend y soportar upgrade WebSocket; Auth/Storage y los endpoints privados no deben caer en `index.html` ni en una caché CDN compartida.
- Mantener respuestas privadas `no-store`; configurar los orígenes HTTP/WebSocket concretos del despliegue. No habilitar comodines como sustituto de esa configuración.

Esta entrega no elige proveedor de hosting ni despliega servicios. Los requisitos deben aplicarse al hosting elegido durante la instalación final.

## Verificación

Detener servidores de desarrollo que ocupen los puertos de las pruebas:

```powershell
npm run check
$env:PEIN_E2E_CHANNEL = 'msedge'
npm run test:pwa
npm run test:e2e -- benchmarks.spec.ts text-simulation.spec.ts voice-simulation.spec.ts hiring.spec.ts learning-library.spec.ts shell-pwa.spec.ts
```

`test:pwa` construye y sirve el build en 4173 con API local y proveedores fake. Ejecuta ocho casos en escritorio, Pixel 7, iPhone 13 e iPad Mini emulados en Chromium. Verifica también que abrir la ayuda desde Cuenta conserva la sesión original. La prueba de actualización modifica temporalmente sólo el HTML/worker compilados para representar una segunda release y los restaura en `finally`. No modifica fuentes ni simula eventos del worker.

La emulación no certifica Safari/WebKit ni instalación física, teclado, safe areas reales o comportamiento del sistema al suspender una PWA. El [checklist del Checkpoint 21](checkpoints/CHECKPOINT-21.md) separa esas verificaciones manuales.

## Referencias

- [Vite PWA: actualización explícita](https://vite-pwa-org.netlify.app/guide/prompt-for-update).
- [Vite PWA: comprobaciones periódicas](https://vite-pwa-org.netlify.app/guide/periodic-sw-updates).
- [Workbox: configuración del build](https://developer.chrome.com/docs/workbox/modules/workbox-build).
- [web.dev: alcance de la caché PWA](https://web.dev/learn/pwa/caching).

Se ha inspeccionado además la API instalada de `vite-plugin-pwa` 1.3.0, incluido `onNeedReload`, para controlar la recarga de cada pestaña.
