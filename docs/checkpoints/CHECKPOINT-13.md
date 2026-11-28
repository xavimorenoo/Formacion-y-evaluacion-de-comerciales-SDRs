# Checkpoint 13 — Informe post-call

Fecha: 2026-10-08. Checkpoint 12 validado por Xavier y confirmado en `7d5b2d6`. Validación manual del 13 completada y aprobada por Xavier el 2026-10-09; commit `72ff2bc`. Entrega cerrada; inicio del 14 autorizado.

## Entrega y decisiones

Informe responsive en `/report/{organizationId}/{simulationId}`, accesible con **Ver informe** tras finalizar la llamada y resolver el coach. Incluye puntuación global, SPIN, extracción, participación por palabras, preguntas/ruido/tiempo, reunión, pain speaker, hipótesis frente a hechos, timeline, transcript anotado, interés/confianza, coach, punto de no retorno, hechos descubiertos y oportunidades no exploradas.

Al abrirlo solicita el job idempotente del 12 si todavía no existe. Consulta cada tres segundos mientras está PENDING/RUNNING; no reinicia FAILED. Transcript, timeline y estados permanecen disponibles durante espera/fallo. No presenta scores provisionales. Fake se declara sin evaluación semántica y los siete criterios sin evidencia quedan N/A. Evidencia rechazada no recibe el grado como puntuación. Se conserva la rúbrica aprobada, sus coeficientes y aproximaciones.

Un nuevo caso de uso de lectura compone ports existentes y una proyección pura del replay. GET `/v1/organizations/{organization_id}/simulations/{simulation_id}/report` requiere participante autorizado, llamada END y coach resuelto. Valida destino de job/resultado frente a la simulación final. No hace llamadas LLM ni escrituras del motor, no crea tablas/migraciones/dependencias. Alembic permanece en `e43f1fc6dbb6`, 27 tablas privadas. [Arquitectura](../ARCHITECTURE.md#aplicación-de-clean-architecture-y-solid-en-el-checkpoint-13) detalla Clean Architecture/SOLID.

Eventos, valores del gráfico, citas, coach y hechos enlazan al UUID del turno; el salto limpia filtros incompatibles y lleva el foco al transcript. Las citas se resaltan con offsets Unicode exactos, incluidos emoji. El gráfico usa estados confirmados de la rama final, con tabla accesible por teclado. No interpola estados de intentos descartados. Sus turnos/coach se resumen por contadores. No se compara automáticamente la hipótesis con una supuesta verdad inferida.

## Verificación

| Comprobación | Resultado |
| --- | --- |
| `npm run check` | PASS: lint/formato, mypy 192 fuentes, TypeScript, 271 backend, 19 frontend y build PWA (30 recursos estáticos) |
| Frontend | PASS: 19 pruebas, seis nuevas de estados/citas/navegación/XSS |
| `npm run test:integration` | PASS: 46 pruebas reales, tres nuevas de informe |
| `npm run api:types` | PASS: DTO y contratos generados |
| E2E Edge / Pixel 7 emulado | Matriz de 28 flujos cubierta: 26 correctos en suite completa y cuatro recorridos afectados repetidos, PASS tras correcciones |
| Proveedor real / despliegue | No ejecutados; datos y evaluadores fake |

Integración verifica GET cerrado, pausa de coach, job pendiente/completado, resultado/coach, no-store, ausencia de datos internos, acceso de otros miembros/empresa/Candidate, revocación del participante, sufijo descartado y rechazo de destino inconsistente. Dominio cubre citas inválidas/Unicode, metadatos excluidos y último snapshot por turno. Frontend cubre solicitud/reintento, cambio de llamada, pendiente/completado, FAILED, cita semántica rechazada y texto escapado.

Incidencias de desarrollo corregidas: el fixture inicial usó nombres de roles que no pertenecen al catálogo; se sustituyeron por SalesManager y OrganizationAdmin. Un fixture de rewind fijaba una secuencia de inicio antes del snapshot real; ahora hereda la secuencia persistida. Vitest falló por EPERM al renombrar temporales dentro del sandbox; la ejecución fuera de esa restricción pasa.

La primera ejecución E2E dio 23/28: timeout inicial de health y aserciones incorrectas sobre etiqueta parcial/cierre automático. La segunda, aislada, dio 26/28; faltaba provocar un cambio irreversible de estado en el fixture. Tras usar tres pitches prematuros y cierre explícito, los cuatro recorridos afectados pasan en ambos tamaños, incluidos emoji y teclado. Esa repetición detectó un traceback al cerrar WebSocket durante la sincronización inicial. Se corrige con captura acotada de WebSocketDisconnect en el límite API existente, sin cambios del motor. La última repetición da 4/4 y ningún ERROR/Traceback; `npm run check` se repitió con el código final, PASS. Los otros 24 recorridos no se repitieron después de este ajuste acotado; no se atribuye un 28/28 a una ejecución completa final.

## Validación manual

Desde PowerShell en la raíz, con Docker Desktop activo:

```powershell
npm run dev:infra
npm run db:migrate
npm run dev
```

Frontend: `http://127.0.0.1:5173`. API local: `http://127.0.0.1:8000/docs`. Usa tu cuenta de desarrollo y una organización con escenario publicado. Si partes de una instalación nueva, sigue el arranque/creación de organización de [README](../../README.md). La guía completa de instalación y uso/admin sigue prevista en el Checkpoint 25.

1. Entrenamiento → Preparar llamada. Registra una hipótesis, deja Coach OFF e inicia. Formula preguntas, finaliza y pulsa **Ver informe**. Deben aparecer la empresa, versión, desenlace y fecha reales. Espera la evaluación del worker; no se muestran datos ficticios durante la espera.
2. Comprueba Global/SPIN, extracción, reunión y autoría del pain. SPIN sin denominador muestra N/A. Las notas explican los pesos, el crédito ofrecido y las aproximaciones de palabras/ruido. Fake declara habilidades semánticas sin evaluar.
3. En Timeline filtra hechos, estado, coach y reunión/pérdida. Pulsa un evento: debe llevarte a su turno confirmado. Busca texto inexistente y después pulsa un evento: limpia la búsqueda y recupera el turno/foco.
4. Pulsa una anotación con cita. El resaltado debe coincidir exactamente con el texto. Prueba emoji en el turno. Abre los valores del gráfico y usa un botón de turno con teclado para navegar.
5. Revisa hechos y sus enlaces de pregunta/respuesta, procedencia y peso. Revisa oportunidades disponibles/bloqueadas y condiciones pendientes. Compara tu hipótesis inicial con los hechos y quién expresó el dolor.
6. Nueva llamada con Coach ON: propón prematuramente «Te ofrezco nuestra solución», reintenta y sustituye el turno por una pregunta. Finaliza: informe asistido, contadores descartados, transcript de la rama final y sin el pitch descartado.
7. En otra llamada, conserva una intervención y desactiva el coach. Repite tres veces «Te ofrezco nuestra solución» sin descubrir hechos privados y finaliza. El informe debe mostrar el punto de no retorno, navegar a su turno y conservar el enlace al turno del coach. Ese punto no fuerza por sí solo el cierre: un fin manual conserva el desenlace INCOMPLETE del motor. Si no hay punto, lo indica explícitamente.
8. Vuelve a la llamada y entra de nuevo al informe: conserva el mismo resultado. Simula desconexión al consultar y recupera con Reintentar. Una evaluación FAILED es terminal: mantiene transcript y muestra el fallo sin inventar scores.
9. Comprueba escritorio, ancho móvil y teclado: sin scroll horizontal global, botones legibles y foco visible. La tabla puede desplazarse dentro de su contenedor.
10. En otro perfil de la misma organización, intenta abrir esa ruta: no devuelve informe ajeno, incluso como SalesManager/OrganizationAdmin. Candidate carece de acceso. Durante una llamada activa o con coach pendiente el endpoint devuelve 409. Las pruebas automáticas verifican además otra empresa y revocación.

Comandos de verificación (sin proveedor real):

```powershell
npm run check
npm run test:integration
$env:PEIN_E2E_CHANNEL = 'msedge'
npm run test:e2e
npm run test:e2e --workspace frontend -- --grep 'natural unverified|user prepares'
npm run api:types
git diff --check
```

## QA de interfaz

Flujo: llamada confirmada → cierre → Ver informe → job durable completado → evento/cita/valor del gráfico → foco en turno → regreso y recuperación del informe. Otros recorridos: rewind con sufijo descartado y pérdida con coach conservado.

Entorno: localhost 5173/API 8000, Auth/PostgreSQL/Redis/worker locales, Edge, escritorio 1365×900 y Pixel 7 emulado. La skill Browser no está disponible en el catálogo de este turno; se usa el Playwright existente del proyecto, sin instalar dependencias. Capturas en el directorio temporal del sistema, fuera de Git.

| Comprobación visual | Estado |
| --- | --- |
| Ruta/título, contenido y ausencia de overlay | PASS en los recorridos de informe |
| Consola y errores de ejecución | PASS: sin errores de cliente ni excepciones de servidor en la repetición final |
| Interacciones y recuperación | PASS: evento/cita Unicode/tabla con Enter, foco, búsqueda y vuelta; coach/rewind/punto |
| Capturas escritorio/móvil y clipping | PASS: inspección de resumen, transcript seleccionado y punto/gráfico, sin desbordamiento global |

Evidencia temporal: `checkpoint-13-desktop.png`, `checkpoint-13-mobile.png`, `checkpoint-13-transcript-{desktop,mobile}.png` y `checkpoint-13-loss-{desktop,mobile}.png`, en `%TEMP%/pein-checkpoint13-20261008`. El contraste de `/100` se corrigió tras la primera inspección. Las capturas muestran datos de prueba y no se incluyen en Git. Logs privados ignorados en `.cache/checkpoint13-check-delivery.log`, `.cache/checkpoint13-integration-full.log` y `.cache/checkpoint13-e2e-navigation-final.log`.

## Inventario exacto

16 nuevos y 15 modificados (31 archivos). Sin cambios de lockfiles, dependencias, migraciones o datos demo.

### Nuevos

```text
backend/app/evaluations/application/report.py
backend/app/evaluations/domain/report.py
backend/app/evaluations/domain/report_events.py
backend/tests/test_post_call_report.py
backend/tests/test_report_integration.py
docs/checkpoints/CHECKPOINT-13.md
frontend/src/features/reports/ConversationReview.tsx
frontend/src/features/reports/LearningReview.tsx
frontend/src/features/reports/ReportPage.test.tsx
frontend/src/features/reports/ReportPage.tsx
frontend/src/features/reports/ScoreSummary.tsx
frontend/src/features/reports/StateChart.tsx
frontend/src/features/reports/api.ts
frontend/src/features/reports/report.css
frontend/src/features/reports/types.test.ts
frontend/src/features/reports/types.ts
```

### Modificados

```text
README.md
backend/app/bootstrap/application.py
backend/app/evaluations/api/routes.py
backend/app/simulations/api/routes.py
docs/ARCHITECTURE.md
docs/DOMAIN.md
docs/PROGRESS.md
docs/ROADMAP.md
docs/SECURITY.md
docs/checkpoints/CHECKPOINT-12.md
frontend/e2e/coaching.spec.ts
frontend/e2e/text-simulation.spec.ts
frontend/src/app/router.tsx
frontend/src/features/simulations/SimulationPage.tsx
frontend/src/shared/api/schema.d.ts
```

## Límites y siguiente paso

No se ha validado un modelo real, dispositivo físico, tablet, iOS o PWA de producción. Los estados del gráfico son los del simulador; participación por palabras no mide tiempo de habla. Sin virtualización de transcripts muy largos, exportación, historial, acceso compartido/equipo o reproceso administrativo. Las citas correctas no certifican la interpretación semántica. Estos límites conservan el alcance de la fase; dashboard SDR empieza en el 14 después de aprobación.

Commit propuesto, sin ejecutar:

```text
feat(evaluation): add interactive post-call report
```

CHECKPOINT 13 COMPLETADO — esperando validación manual.
