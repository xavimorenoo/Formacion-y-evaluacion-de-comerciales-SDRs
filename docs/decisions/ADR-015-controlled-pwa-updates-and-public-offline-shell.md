# ADR-015 — Actualizaciones controladas y estructura offline pública

Fecha de entrega: 2026-10-19. Implementado y verificado en el Checkpoint 21; cierre autorizado por Xavier tras verificación propia del agente. Checkpoint 20 cerrado y aprobado en `aed2062` el 2026-10-16.

## Problema

La base PWA del 4 ya tenía manifest, iconos y un worker con actualización explícita. El registro estaba ligado a un aviso que se desmontaba en llamadas ordinarias, pero podía ofrecer recargar durante llamadas de candidatos. El arranque offline dependía de inicializar Auth por red. El ciclo por defecto del plugin podía recargar otras pestañas cuando cambiaba el controlador.

## Decisión

Un proveedor de infraestructura de UI permanece montado en la raíz: separa registro/instalación/actualización del aviso y de las pantallas públicas. El estado y sus acciones se exponen por un contexto acotado. Las funciones de recarga y confirmación son adaptadores sustituibles en pruebas. La política de rutas incluye llamadas ordinarias y de candidatos. No toca dominio de simulaciones, scoring, backend, voz ni proveedores de IA.

Se conserva `generateSW` y la versión instalada del plugin. `skipWaiting` y `clientsClaim` no se fuerzan de forma automática. Se neutraliza la recarga automática del plugin con `onNeedReload`; un cambio nativo de controlador sólo recarga con consentimiento vigente de esa pestaña, misma URL, red y ruta segura. El consentimiento se consume siempre y caduca a los quince segundos. Otras pestañas conservan sesión, formulario y llamada. Un listener nativo de worker pendiente evita depender exclusivamente de la heurística temporal de Workbox durante releases cercanas.

Comprobación manual y horaria visible/conectada, sin activación automática. Fallos acotados ofrecen reintento. La solicitud nativa de instalación se consume una sola vez y se maneja su rechazo. No se persisten preferencias, identidad o eventos de instalación.

`/install` y `/offline` son públicas. Sus enlaces desde Cuenta y el aviso offline abren otra pestaña: la ayuda pública no debe desmontar el árbol de autenticación ni cerrar la sesión en memoria de la pestaña original. El arranque comprueba la configuración pública de acceso sin cachearla; un fallo real de red o timeout de diez segundos en esa consulta lleva al fallback antes de inicializar datos de la organización. Una indicación offline del navegador no bloquea por sí sola el acceso. Una caída durante el uso no desmonta el árbol privado ni pierde estado de trabajo en memoria. Las acciones de React Query usan `networkMode: always` y `retry: false` para fallar en lugar de quedar pausadas y enviarse al reconectar. No hay Background Sync ni nueva cola del navegador; los trabajos ya recibidos por el backend conservan su semántica.

El worker precachea sólo recursos públicos del build, sin runtime caching, bajo `pein-public`. Excluye familias de API/Auth/Storage del fallback de navegación. Sesiones, consultas, transcript, informes y audio no se añaden a almacenamiento persistente. No hay nuevas dependencias, entidades, permisos, tablas o migraciones. Continúan 33 tablas privadas y head `975d1408d700`.

Manifest con identidad estable, viewport con `viewport-fit=cover`, safe areas, altura dinámica de llamada y controles de instalación de al menos 44 px. Instrucciones para Safari iPhone/iPad y menú de instalación de Android/escritorio; detección de standalone por APIs del navegador, sin inferir instalación a partir de user agent.

## Verificación y límites

Pruebas de lifecycle cubren consentimiento, expiración, navegación intermedia, pestañas externas, llamadas de ambos tipos, instalación de un uso, rechazo y errores de registro/comprobación. Un test de React Query verifica fallo offline sin replay al recuperar conexión.

E2E separado sobre build de producción, API local y proveedores fake: ocho casos en escritorio, Android, iPhone y tablet emulados en Chromium. Comprueba manifest/installability, assets, arranque offline profundo, exclusión de API, recuperación, caché/storage públicos, sesión conservada al abrir ayuda desde Cuenta y actualización de worker real mientras otra pestaña mantiene una llamada. La segunda release modifica únicamente el índice público y su revisión en el worker compilado; se restaura al terminar. No sustituye una validación del despliegue real con assets de distintas releases.

La instalación física y Safari/WebKit no se certifican con emulación Chromium. La PWA necesita una visita previa y caché conservada para abrirse offline. El hosting debe conservar assets con hash de versiones anteriores y aplicar revalidación a HTML/worker/manifest; no se elige ni despliega hosting en esta fase. [Guía PWA](../PWA.md) detalla requisitos y fuentes primarias.

## Alternativas

Actualizar automáticamente arriesga perder formularios, sesiones o llamadas. Persistir tokens y datos de negocio para simular trabajo offline amplía el modelo de seguridad y sincronización sin ser necesario para esta fase. Un worker personalizado con sincronización de mutaciones duplicaría infraestructura. Se mantiene la sesión en memoria y un fallback público explícito.

La auditoría de seguridad completa, observabilidad/performance y guía general permanecen en 22-25. Xavier autoriza el cierre del 21 y el comienzo del 22 el 2026-10-19; las limitaciones de instalación física siguen registradas.
