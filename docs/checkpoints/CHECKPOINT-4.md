# Checkpoint 4 — App shell y design system

Fecha de cierre técnico: 2026-09-16. Estado: implementado, verificado y validado manualmente por Xavier; commit e inicio del Checkpoint 5 autorizados. No se ha realizado un despliegue.

## Alcance entregado

- Shell autenticado bajo `/app`, con sidebar de escritorio, cabecera contextual y navegación inferior móvil.
- Inicio responsive con estado vacío honesto y disponibilidad real de API, PostgreSQL y Redis.
- Selector de organización y perfil compartidos mediante un único contexto de workspace.
- Rutas preparadas para Inicio, Entrenamiento, Escenarios, Historial, Analítica, Equipo y Cuenta. Las capacidades futuras muestran un placeholder explícito y no simulan funcionalidad.
- Sistema visual claro basado en tokens CSS, tipografía de sistema, iconos Lucide, foco visible, contraste, safe areas y reducción de movimiento.
- Componentes básicos de marca, vacío, carga y error; límite global de error y error de router recuperable.
- PWA inicial con manifiesto, iconos normal/maskable, Apple Touch Icon, service worker, instalación, aviso offline y actualización solicitada al usuario.
- Carga diferida de páginas autenticadas y compatibilidad de las rutas antiguas `/account` mediante redirección.

No se han incorporado escenarios, simulaciones, IA, dashboards ni datos ficticios de producto.

## Arquitectura y decisiones

1. **Un shell, dos presentaciones de navegación.** `AppShell` compone la sesión, el workspace y el contenido. Sidebar y barra móvil consumen la misma definición tipada, evitando dos fuentes de rutas.
2. **Estado de workspace compartido.** Perfil, organizaciones y selección activa se obtienen una vez. Cabecera y cuenta dejan de duplicar peticiones y mantienen la misma organización seleccionada.
3. **Capas frontend explícitas.** `app` compone, `features` conoce casos de uso actuales y `shared` contiene UI, errores y PWA sin importar features. La evidencia SOLID está en [ARCHITECTURE](../ARCHITECTURE.md#aplicación-de-clean-architecture-y-solid-en-el-checkpoint-4).
4. **Estados vacíos honestos.** Las rutas de fases posteriores explican que la capacidad llegará en su checkpoint. Esto permite validar navegación sin fingir negocio.
5. **CSS propio y tokens.** El alcance no necesitaba incorporar un framework visual completo. Variables y componentes pequeños cubren el sistema actual con menos superficie y sin encerrar futuras features en una librería.
6. **Sesión volátil conservada.** Instalar la PWA no cambia la decisión de seguridad del Checkpoint 3: tokens y consultas privadas siguen solo en memoria.
7. **PWA estática y privada por defecto.** Workbox precachea el build público. `/api` se excluye del fallback y no existe caché runtime de Auth, perfil u organizaciones.
8. **Actualización controlada.** `registerType: prompt` presenta una acción explícita para actualizar. No se recarga automáticamente una tarea activa.
9. **Base en el 4, endurecimiento en el 21.** Esta fase demuestra instalación y ciclo del service worker. Dispositivos físicos, HTTPS productivo, políticas avanzadas de caché y fallback definitivo permanecen en el Checkpoint 21.

## Rutas y comportamiento

| Ruta | Comportamiento actual |
| --- | --- |
| `/` | Envía a `/app` con sesión o a `/login` sin ella |
| `/login` | Acceso y registro dentro de `AccessFrame` |
| `/app` | Inicio del shell autenticado |
| `/app/training` | Estado vacío de Entrenamiento |
| `/app/scenarios` | Estado vacío de Escenarios |
| `/app/history` | Estado vacío de Historial |
| `/app/analytics` | Estado vacío de Analítica |
| `/app/team` | Estado vacío de Equipo |
| `/app/account` | Perfil, organizaciones, miembros y soporte existentes |
| `/account` | Redirección compatible a `/app/account` |
| `/status` | Disponibilidad pública de backend e infraestructura |

## PWA e instalación local

Con Docker Desktop arrancado:

```powershell
npm run dev:infra
npm run dev
```

Abrir [http://127.0.0.1:5173](http://127.0.0.1:5173) en Edge o Chrome. Usar el aviso **Instalar Pein**, el icono de la barra de direcciones o **Aplicaciones > Instalar Pein**. La app debe abrirse en una ventana independiente con el nombre y los iconos de Pein.

El shell está disponible desde el precache una vez registrado el service worker. Los datos de sesión, cuenta, organización y salud real requieren conexión; recargar o volver a abrir exige login. En Android, la entrada del navegador es **Instalar aplicación** o **Añadir a pantalla de inicio**. En Safari para iOS/iPadOS es **Compartir > Añadir a pantalla de inicio**. Esos dispositivos se comprobarán exhaustivamente en el Checkpoint 21.

El build de producción se puede inspeccionar con:

```powershell
npm run build
npm run preview --workspace frontend
```

El preview sirve el artefacto PWA en `http://127.0.0.1:4173`; no sustituye el proxy de desarrollo para probar operaciones autenticadas.

## Diseño y revisión visual

Se generó primero un concepto visual mediante ImageGen y después se implementó el shell. Artefactos de la máquina de validación, fuera de Git:

- Concepto: `C:/Users/<usuario>/.codex\generated_images\01a084f9-e99e-70d0-93aa-c222f2a63c97\exec-46ebea17-333e-446b-9a29-37dd68f8ed1c.png`.
- Capturas: `C:/Users/<usuario>/.codex\visualizations\2026\09\09\01a084f9-e99e-70d0-93aa-c222f2a63c97\checkpoint-4\cp4-{desktop|mobile}-{home|account}.png`.

La captura se automatizó con Playwright sobre Microsoft Edge: 1365×900 para escritorio y perfil Pixel 7 de 412×839 CSS px para móvil. El PNG móvil conserva el device pixel ratio del dispositivo emulado. El navegador integrado no pudo arrancar en la validación anterior por una instalación local incompleta de `kernel.js`; se aplicó el fallback Edge/Playwright y se inspeccionaron concepto y capturas finales con `view_image` en resolución original.

| Punto comparado | Resultado final |
| --- | --- |
| Sidebar fijo, marca y destino activo | Coincide en estructura, ritmo y acento verde; mantiene Cuenta y Cerrar sesión en el pie. |
| Cabecera de organización y usuario | Coincide en jerarquía y controles; usa los datos reales del Checkpoint 3. |
| Titular y texto de Inicio | Coincide con «Buenos días, Equipo.» y el mensaje de preparación. |
| Vacío central y salud del sistema | Coinciden icono, título, descripción, separador, tres servicios y enlace de estado. |
| Navegación móvil | Coincide en cuatro destinos, iconos, etiqueta y marcador activo; respeta safe area. |
| Paleta, bordes, tipografía y aire | Fidelidad alta: blanco cálido, verdes sobrios, bordes finos, jerarquía editorial y sin gradientes. |

La copy implementada coincide con la seleccionada en el concepto para navegación, titular, vacío, servicios y acción de estado. En las capturas E2E, `Acme Sales de prueba` y `Equipo de prueba` proceden de fixtures reales; Inicio usa el primer nombre `Equipo`. El icono del vacío incorpora una marca de confirmación para comunicar que el espacio está listo. La captura móvil muestra el viewport real sin el marco físico decorativo del concepto. Cuenta integra la UI funcional del Checkpoint 3, que no formaba parte del concepto de Inicio. Fidelidad visual final: alta y adecuada para el alcance responsive del checkpoint.

## Inventario exacto

Respecto a `7025771`: 23 archivos modificados y 28 creados; 0 eliminados.

### Modificados

- `.gitignore`
- `README.md`
- `docs/ARCHITECTURE.md`
- `docs/PROGRESS.md`
- `docs/ROADMAP.md`
- `docs/SECURITY.md`
- `frontend/.prettierignore`
- `frontend/e2e/bootstrap.spec.ts`
- `frontend/e2e/identity.spec.ts`
- `frontend/eslint.config.js`
- `frontend/index.html`
- `frontend/package.json`
- `frontend/src/app/App.tsx`
- `frontend/src/app/router.tsx`
- `frontend/src/features/account/AccountPage.tsx`
- `frontend/src/features/auth/AuthLayout.tsx`
- `frontend/src/features/auth/LoginPage.tsx`
- `frontend/src/pages/NotFoundPage.tsx`
- `frontend/src/pages/StatusPage.tsx`
- `frontend/src/shared/styles/base.css`
- `frontend/src/vite-env.d.ts`
- `frontend/vite.config.ts`
- `package-lock.json`

### Creados

- `docs/checkpoints/CHECKPOINT-4.md`
- `frontend/e2e/shell-pwa.spec.ts`
- `frontend/public/apple-touch-icon-180x180.png`
- `frontend/public/favicon.ico`
- `frontend/public/maskable-icon-512x512.png`
- `frontend/public/pwa-192x192.png`
- `frontend/public/pwa-512x512.png`
- `frontend/public/pwa-64x64.png`
- `frontend/public/pwa-source.svg`
- `frontend/pwa-assets.config.ts`
- `frontend/src/app/EntryPage.tsx`
- `frontend/src/app/layout/AccessFrame.tsx`
- `frontend/src/app/layout/AppShell.tsx`
- `frontend/src/app/layout/MobileNavigation.tsx`
- `frontend/src/app/layout/Sidebar.tsx`
- `frontend/src/app/layout/TopBar.tsx`
- `frontend/src/app/layout/navigation.ts`
- `frontend/src/features/dashboard/HomePage.tsx`
- `frontend/src/features/workspace/WorkspaceProvider.tsx`
- `frontend/src/features/workspace/context.ts`
- `frontend/src/pages/ComingSoonPage.tsx`
- `frontend/src/shared/errors/AppErrorBoundary.tsx`
- `frontend/src/shared/errors/RouteErrorPage.tsx`
- `frontend/src/shared/pwa/PwaPrompt.tsx`
- `frontend/src/shared/ui/Brand.tsx`
- `frontend/src/shared/ui/EmptyState.tsx`
- `frontend/src/shared/ui/ErrorState.tsx`
- `frontend/src/shared/ui/LoadingState.tsx`

## Verificación automatizada

Ejecutada con Node 22.19.0, npm 11.19.1, Python 3.12.14, Edge y el stack local real:

| Comando | Resultado |
| --- | --- |
| `npm run lint` | PASS: Ruff y ESLint sin avisos |
| `npm run typecheck` | PASS: 80 archivos Python con mypy estricto y TypeScript estricto |
| `npm run test` | PASS: 43 tests backend y 11 tests frontend |
| `npm run build` | PASS: 2.114 módulos, bundle inicial 420,97 kB / 131,73 kB gzip |
| Build PWA | PASS: manifiesto, `sw.js`, Workbox y 14 entradas / 666,65 KiB precacheadas |
| `npm run test:e2e` | PASS: 16 pruebas en escritorio y Pixel 7, 47,1 s |

Los E2E comprueban API real, recuperación de error, rutas desconocidas, registro y confirmación, login, perfil, organización, sesión volátil, logout, shell, navegación, ruta activa, placeholder honesto y ausencia de overflow. Para PWA validan manifiesto `standalone`, `start_url`, iconos 192/512/maskable, disponibilidad de todos los iconos, service worker activo y ausencia de errores de instalación atribuibles a la app. Edge solo devuelve `in-incognito`, esperado por el contexto aislado de Playwright.

## Validación manual

1. Ejecutar `npm run dev:infra` y `npm run dev`; abrir `/login` en Edge o Chrome e iniciar sesión con una cuenta confirmada.
2. Con ancho de escritorio, comprobar sidebar, cabecera, organización activa, nombre/avatar y contenido de Inicio. Entrar en cada destino y confirmar su marcador activo.
3. Verificar que Entrenamiento, Escenarios, Historial, Analítica y Equipo muestran su estado vacío y no presentan datos ni acciones simuladas.
4. Abrir Cuenta, cambiar la organización desde la cabecera y confirmar que selector y contenido usan la misma selección.
5. Recorrer la interfaz solo con teclado. El enlace **Saltar al contenido** debe aparecer con foco; enlaces, botones y selects deben mostrar foco visible y orden lógico.
6. Reducir a 412×839 o usar emulación Pixel 7. Confirmar cabecera compacta, barra inferior con Inicio/Entrenar/Historial/Cuenta, scroll vertical, safe area y ausencia de desplazamiento horizontal.
7. Abrir `/status`, detener temporalmente FastAPI y comprobar el estado de error y la acción de reintento. Reiniciar FastAPI y confirmar la recuperación. No detener la infraestructura si no se desea probar también sus estados degradados.
8. Instalar Pein desde el aviso, la barra o el menú del navegador. Confirmar nombre, icono, ventana independiente y navegación interna.
9. Cerrar y reabrir la PWA. Debe pedir login porque la sesión es volátil. Desconectar la red después de una carga y comprobar que el shell puede aparecer, pero comunica que cuenta, organización y salud necesitan conexión.
10. Si aparece **Nueva versión disponible**, posponerla y comprobar que la app continúa; después usar **Actualizar** fuera de una tarea activa.

Al terminar:

```powershell
npm run infra:down
```

## Límites conocidos

- La instalación manual fue completada y aprobada por Xavier; la automatización verifica además los criterios atribuibles a la aplicación.
- Playwright no puede aceptar el diálogo de instalación desde su contexto incógnito. Por eso `in-incognito` se excluye y la instalación visible forma parte del checklist.
- iOS, Android y tablet físicos, HTTPS de producción y estrategias avanzadas de caché/fallback pertenecen al Checkpoint 21.
- El shell offline no contiene datos privados y no permite trabajar con cuenta u organización sin red.
- Los destinos futuros son placeholders declarados, no implementación parcial de esos módulos.

## Commit autorizado

```text
feat(web): add responsive application shell and PWA foundation
```

Validación manual recibida y commit autorizado por Xavier el 2026-09-16.
