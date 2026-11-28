# Checkpoint 17 — AI Scenario Generator

Entrega: 2026-10-12. Verificación automatizada: 2026-10-10; revisión final de Git/documentación: 2026-10-12. Estado: validado manualmente y aprobado por Xavier el 2026-10-12 para cierre y commit. Checkpoints 0-16 aprobados; el 16 quedó confirmado en `4f353f6`. Esta entrega corresponde sólo al 17.

## Alcance entregado

Descripción → generar borrador → revisar supuestos/desenlaces → editar → guardar/validar → confirmar revisión → publicar explícitamente. OrganizationAdmin y SalesManager acceden desde **Escenarios > Generar con IA**. El generador acepta 20-3000 caracteres y dificultad fácil/media/difícil. Abre el editor existente con una propuesta privada completa y ninguna versión publicada. Generar y guardar nunca publican.

Prompt separado, JSON Schema estricto y proveedor configurable sobre `LLMPort`. Fake local identificado: caso ficticio fijo, sin adaptación a la descripción, con preset elegido. La UI indica el envío de la descripción al proveedor configurado y la necesidad de revisar el contenido. No se solicita una credencial nueva ni se configura/consume un endpoint real para las suites.

Validación de referencias/grafo existente y perfil generado con SPIN 10-40 % del peso privado por capa, hechos distintos, nombre de persona coherente, control de copia literal pública, objeciones alcanzables y dependencias/condiciones imposibles. Desenlaces previstos incluyen reunión cualificada y pérdida; son guías editoriales de la propuesta inicial. El motor existente conserva sus reglas y decide el resultado real.

## Decisiones y arquitectura

- `ScenarioGenerationPort` y workflow separado: autorización inicial, proveedor fuera de SQL, deadline global de 45 segundos, transacción nueva, bloqueo de organización y reautorización antes de crear. Una revocación o error impide persistir.
- Adaptador sobre el proveedor compartido, prompt versión/hash y 4000 tokens de salida; máximo compatible 6000 sólo para esta operación. UUIDs, preset, políticas y condiciones se compilan en servidor. Error seguro sin borrador parcial o fallback automático.
- Escenario, borrador completo y auditoría se crean atómicamente. Una columna JSONB nullable privada conserva proveedor/modelo, prompt y notas/desenlaces; no se persiste la descripción de entrada. Runtime no tiene UPDATE de la columna y el DTO de edición no la admite.
- Guardar conserva la procedencia; publicar exige `reviewed_generation=true`, revisión esperada e invariantes. Cualquier edición o nueva revisión invalida la confirmación de UI. Borradores manuales mantienen su flujo anterior. `ScenarioVersion`, hash, scoring y worker se conservan.
- SRP separa workflow, compilación, validación pura, repositorio y UI; ISP añade un port específico y DIP mantiene frameworks fuera de dominio/aplicación. Bootstrap inyecta el adaptador. No se añaden dependencias ni un editor/motor paralelo.
- Migración head `81c6a440e917`, desde `49cad21d185f`. Treinta tablas privadas y RLS/grants existentes; no hay ampliación pública/worker. Nueva ruta diferida y consultas por usuario/empresa, `no-store` y sin persistencia privada PWA.

[ADR-011](../decisions/ADR-011-ai-assisted-scenario-generation.md) recoge fundamentos y límites. Instalación, uso y administración completos siguen en el Checkpoint 25; README mantiene arranque local y uso del generador.

## Verificación automatizada

| Comprobación | Resultado |
| --- | --- |
| Unidades nuevas: generación, fallo, salida maliciosa, timeout y revocación | PASS, 26 casos incluidos en backend |
| Integración focalizada generador/editor/infra tras corrección de NULL | PASS, 13/13 |
| `npm run db:migrate` | PASS; head `81c6a440e917` |
| `npm run db:check` | PASS; sin drift |
| `npm run api:types` | PASS; contrato TypeScript actualizado |
| `npm run check` final | PASS; lint/formato, mypy 244 fuentes, TypeScript, 309 backend, 40 frontend y build PWA |
| `npm run test:integration` completo | PASS; 60/60 en 476,98 s |
| E2E generador inicial escritorio/móvil | PASS, 2/2, 36,2 s |
| E2E generador/editor/hiring/llamada/shell-PWA | PASS tras recheck; 12 casos distintos verificados, ejecución inicial 11/12 y llamada aislada 2/2 |
| `git diff --check` | PASS |

Tests nuevos: tres presets, tipos/claves estrictos, ausencia/repetición de facts/objeciones/desenlaces, copia privada, grafo imposible, condiciones contradictorias, ciclos fact-objeción y alternativa válida. El proveedor se comprueba fuera de SQL, con revocación y timeout sin escritura. MockTransport verifica presupuesto específico sin red. Integración real comprueba roles/tenant, procedencia inmutable, cero versiones al generar y publicación explícita tras corregir una edición inválida.

Incidencia resuelta: la primera regresión detectó dos fallos del editor manual porque SQLAlchemy codificaba `None` como null de JSON en la nueva columna. Se fijó `JSONB(none_as_null=True)` para almacenar NULL de SQL; los trece casos focalizados pasaron después. No se relajó la restricción que exige objeto JSON cuando existe procedencia.

Build PWA: 45 recursos públicos y 838,87 KiB. Dos avisos de anotaciones `/* @__PURE__ */` de Zod ya existentes durante bundling; Vite retira esas anotaciones y termina correctamente. No son errores de consola del navegador.

Incidencia temporal de QA: la ejecución conjunta con integración dejó la llamada móvil en `Conectando` al agotar los cinco segundos de la aserción. El DOM mostró pantalla de llamada, WebSocket aceptado y editor aún deshabilitado. Una vez terminada integración, el recorrido de llamada pasó en escritorio/móvil (2/2, 1,2 min), sin cambiar código ni ampliar timeouts. El fallo no se reprodujo sin carga paralela; no se considera una medición de performance de producción y su causa no se afirma como demostrada.

## QA del frontend

Flujo comprobado: login → seleccionar organización → Escenarios → Generar con IA → dificultad difícil → generar → editor DRAFT sin versiones → revisar → editar título y perder confirmación → guardar → facts/grafo/preview → confirmar → publicar una versión sellada.

Entorno: Windows, Supabase/Auth/PostgreSQL locales, fake, API `http://127.0.0.1:8000` y frontend `http://127.0.0.1:5173`. Playwright existente, Chromium escritorio 1365×900 y Pixel 7 emulado 393×800. Browser plugin no disponible; se usó el workflow del repositorio sin instalar dependencias.

| Comprobación renderizada del generador | Resultado y evidencia |
| --- | --- |
| Identidad de página | PASS; URL de generación/editor y título Pein correctos |
| Contenido significativo | PASS; formulario, guía, propuesta y versión sellada visibles |
| Overlay de framework | PASS; ningún overlay Vite |
| Consola | PASS; sin errores ni warnings relevantes en ambos recorridos |
| Responsive y capturas | PASS; seis capturas inspeccionadas, sin overflow global |
| Interacción | PASS; publicación bloqueada antes de revisar, edición invalida revisión y un único POST explícito publica |

Revisión visual: formulario en dos columnas en escritorio y apilado en móvil, texto legible, revisión/checkbox accesibles mediante scroll y confirmación de versión sellada. Capturas fuera de Git en `%TEMP%/pein-checkpoint17-20261010`: `checkpoint-17-generator-desktop.png`, `checkpoint-17-generator-mobile.png`, `checkpoint-17-review-desktop.png`, `checkpoint-17-review-mobile.png`, `checkpoint-17-published-desktop.png` y `checkpoint-17-published-mobile.png`.

## Comandos para reproducir

Desde la raíz, con Docker Desktop disponible:

```powershell
npm run dev:infra
npm run dev
```

En otra terminal, si necesitas cuentas locales por rol:

```powershell
npm run seed:local
```

Credenciales sólo en `.cache/demo-accounts.json`, ignorado. Entrar en `http://127.0.0.1:5173/login` con OrganizationAdmin o SalesManager y elegir organización. El registro alternativo confirma correo mediante Mailpit local. Mantener `PEIN_LLM_PROVIDER=fake` para reproducir esta entrega. Configuración compatible en README; la calidad de un endpoint real queda sin validar.

Verificaciones técnicas (detener API/frontend de desarrollo antes de E2E, que arranca sus propios servidores):

```powershell
npm run db:migrate
npm run db:check
npm run api:types
npm run check
npm run test:integration
npm run test:e2e -- scenario-generator.spec.ts scenario-builder.spec.ts hiring.spec.ts text-simulation.spec.ts shell-pwa.spec.ts
git diff --check
```

## Validación manual

- [ ] OrganizationAdmin/SalesManager ve **Generar con IA**; SDR, Coach y Candidate no reciben formulario ni acceso autorizado.
- [ ] Describir situación y seleccionar fácil/media/difícil; generar abre DRAFT, cuatro capas SPIN, objeción y cero versiones. El fake se identifica como ejemplo fijo.
- [ ] Revisar briefing/persona, facts privados, dependencias, dificultad, objeciones y preview; el contenido público no entrega hechos de descubrimiento.
- [ ] Leer supuestos y desenlaces; **Publicar versión** está deshabilitado hasta confirmar revisión.
- [ ] Confirmar, editar título y comprobar que se pierde la confirmación; guardar obliga a confirmar otra vez.
- [ ] Quitar una capa SPIN o crear una dependencia inválida y guardar: errores visibles y publicación bloqueada. Corregir y guardar restaura validación.
- [ ] Confirmar y publicar explícitamente: una versión sellada; Entrenamiento permite preparar ese escenario. Generación/guardado no publican.
- [ ] Crear/editar/publicar un escenario manual para comprobar su recorrido anterior.
- [ ] Cambiar empresa o entrar sin permisos: no se conserva acceso a la propuesta privada anterior. Recargar requiere login por la sesión en memoria existente.

## Límites conocidos

- Fake fijo y transporte simulado: no certifican adaptación semántica ni calidad/compatibilidad de un proveedor real.
- Alcanzabilidad conservadora de estructura; no prueba secuencia completa realizable, verdad o coherencia comercial. Copia literal no cubre paráfrasis. Revisión humana obligatoria.
- Notas/desenlaces de la propuesta inicial, sin regeneración al editar. Desenlaces reales siguen el motor. Perfil generado se conserva al editar/publicar.
- Generación síncrona con deadline local; sin streaming, jobs, idempotencia de petición ni garantía de cancelación remota. Reintentar explícitamente puede crear otro borrador.
- Emulación Chromium/Pixel 7; Safari/iOS, dispositivos físicos y PWA de producción siguen en el 21/25. Auditoría exhaustiva en el 22; performance/`ai_runs` en el 23.
- Sin commit del 17, despliegue o trabajo del 18. Guía completa en el 25.

## Inventario exacto

15 archivos creados y 27 modificados respecto a `4f353f6`. No se añaden dependencias. Capturas, logs y auxiliares de QA están fuera de Git.

### Creados

- `backend/app/ai/infrastructure/scenario_fixture.py`
- `backend/app/scenarios/api/generation_routes.py`
- `backend/app/scenarios/application/generation.py`
- `backend/app/scenarios/domain/generation.py`
- `backend/app/scenarios/infrastructure/generator.py`
- `backend/migrations/versions/81c6a440e917_add_scenario_generation_metadata.py`
- `backend/tests/test_scenario_generation.py`
- `backend/tests/test_scenario_generation_integration.py`
- `docs/checkpoints/CHECKPOINT-17.md`
- `docs/decisions/ADR-011-ai-assisted-scenario-generation.md`
- `frontend/e2e/scenario-generator.spec.ts`
- `frontend/src/features/scenarios/GenerationReview.tsx`
- `frontend/src/features/scenarios/ScenarioGeneratorPage.test.tsx`
- `frontend/src/features/scenarios/ScenarioGeneratorPage.tsx`
- `frontend/src/features/scenarios/generation.css`

### Modificados

- `README.md`
- `backend/app/ai/application/contracts.py`
- `backend/app/ai/infrastructure/compatible.py`
- `backend/app/ai/infrastructure/fake.py`
- `backend/app/bootstrap/ai.py`
- `backend/app/bootstrap/application.py`
- `backend/app/bootstrap/authentication.py`
- `backend/app/scenarios/api/routes.py`
- `backend/app/scenarios/api/schemas.py`
- `backend/app/scenarios/application/builder.py`
- `backend/app/scenarios/domain/models.py`
- `backend/app/scenarios/infrastructure/repository.py`
- `backend/app/scenarios/infrastructure/serialization.py`
- `backend/app/scenarios/infrastructure/tables.py`
- `backend/tests/test_local_infrastructure.py`
- `docs/AI_ARCHITECTURE.md`
- `docs/ARCHITECTURE.md`
- `docs/DOMAIN.md`
- `docs/PROGRESS.md`
- `docs/ROADMAP.md`
- `docs/SECURITY.md`
- `frontend/src/app/router.tsx`
- `frontend/src/features/scenarios/ScenarioBuilderPage.tsx`
- `frontend/src/features/scenarios/ScenariosPage.tsx`
- `frontend/src/features/scenarios/api.ts`
- `frontend/src/features/scenarios/validation.ts`
- `frontend/src/shared/api/schema.d.ts`

## Commit propuesto y cierre

```text
feat(scenarios): add AI-assisted scenario generation
```

Xavier completó la validación manual y autorizó el commit y el inicio del Checkpoint 18, Voice MVP, el 2026-10-12. La guía completa de instalación/uso/admin permanece en el 25.

CHECKPOINT 17 VALIDADO Y APROBADO — autorizado cierre y avance al 18.
