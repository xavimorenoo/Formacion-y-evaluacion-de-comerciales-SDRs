# Checkpoint 6 — Scenario Builder

Fecha de cierre técnico: 2026-09-17. Fecha de validación manual: 2026-09-18. Estado: aprobado por Xavier; commit e inicio del Checkpoint 7 autorizados.

## Alcance entregado

- Biblioteca tenant de escenarios con título, descripción, estado, última versión y acciones permitidas.
- Creación de escenarios con un borrador inicial utilizable.
- Editor responsive dividido en brief público, prospecto, facts/SPIN, grafo, dificultad, objeciones y preview.
- Guardado de borrador con revisión optimista y aviso ante cambios concurrentes.
- Validación de claves, referencias, dependencias propias, referencias inexistentes, ciclos, profundidad, pesos, ruido, objeciones y límites de dificultad.
- Estados `DRAFT`, `PUBLISHED` y `ARCHIVED`, derivados de versiones y fecha de archivo.
- Publicación explícita con confirmación y creación de una versión sellada inmutable.
- Historial resumido de versiones con número, hash, autor y fecha.
- Archivo y restauración; un escenario archivado no admite guardado ni publicación.
- Preview seguro construido solo con información pública.
- Navegación a Escenarios en sidebar y barra móvil.
- API, persistencia, RLS, auditoría y pruebas para el flujo completo.

No se han incorporado motor de simulación, reglas de éxito o fracaso, conversación, proveedor LLM, IA, evaluación ni dashboards.

## Ciclo de vida y publicación

`ScenarioDraft` es el único objeto mutable del flujo. El guardado compara `expected_revision` con la revisión persistida; una discrepancia devuelve conflicto y conserva el cambio más reciente. El formulario puede mantener temporalmente un grafo no publicable para que la persona lo corrija, pero cada valor sigue sujeto a sus tipos y rangos.

Publicar realiza una acción explícita:

1. exige `scenario.manage` y `scenario.publish`;
2. rechaza un escenario archivado o un borrador con problemas;
3. bloquea la identidad del escenario y calcula el siguiente número;
4. convierte el snapshot actual en `ScenarioVersion`;
5. inserta cabecera e hijos y sella la versión en la misma transacción;
6. registra el evento de auditoría y devuelve número y hash.

Una nueva edición conserva todas las versiones anteriores. La versión 2 nunca modifica la 1. El estado `PUBLISHED` indica que existe al menos una versión sellada; no convierte el borrador en inmutable.

## API y autorización

| Método y ruta | Uso | Capacidad |
| --- | --- | --- |
| `GET /v1/organizations/{org}/scenarios` | Catálogo mínimo | `scenario.read` |
| `POST /v1/organizations/{org}/scenarios` | Crear identidad y borrador | `scenario.manage` |
| `GET /v1/organizations/{org}/scenarios/{id}` | Borrador, problemas y versiones | `scenario.manage` |
| `PUT /v1/organizations/{org}/scenarios/{id}/draft` | Guardar con revisión esperada | `scenario.manage` |
| `POST /v1/organizations/{org}/scenarios/{id}/publish` | Crear versión sellada | `scenario.manage` y `scenario.publish` |
| `PATCH /v1/organizations/{org}/scenarios/{id}/state` | Archivar o restaurar | `scenario.manage` |

| Rol | Catálogo mínimo | Crear/editar/archivar | Publicar | Detalle privado |
| --- | --- | --- | --- | --- |
| OrganizationAdmin | Sí | Sí | Sí | Sí |
| SalesManager | Sí | Sí | Sí | Sí |
| Coach | Sí | No | No | No |
| SDR | Sí | No | No | No |
| Candidate | No | No | No | No |

La respuesta del catálogo para Coach y SDR no incluye brief, persona, facts, dependencias, objeciones ni configuración. El preview del editor solo está disponible para quienes administran el escenario y muestra la misma frontera pública que podrá usar el briefing futuro.

## Persistencia y seguridad

La revisión `c2a7d4e91b63`, posterior a `9b67e2ac41f0`, crea `scenario_drafts`. La tabla usa `(organization_id, scenario_id)` como clave primaria y FK tenant a `scenarios`; guarda brief, persona, dificultad, facts, dependencias y objeciones como snapshots JSONB estructurados, además de revisión, usuario y fecha de actualización.

La tabla tiene RLS activada y forzada. Leer o escribir el borrador requiere contexto de la misma organización y `scenario.manage`. `anon`, `authenticated` y `service_role` no tienen privilegios sobre ella ni acceso al schema privado. El runtime no puede saltarse RLS ni desellar versiones.

La API mantiene `Cache-Control: no-store`, revalida identidad, membresía y permisos en cada petición y registra correlación sin cuerpos privados. La preview no mezcla la vista de autor con el futuro estado interno de una simulación.

## Clean Architecture y SOLID

- `domain/models.py` posee estados, borrador, problemas y conversión a versión, sin dependencias de frameworks.
- `application/builder.py` contiene el caso de uso y DTO internos; depende de ports y de la política de autorización.
- `api/routes.py` y `api/schemas.py` adaptan HTTP/Pydantic sin contener reglas de publicación.
- `infrastructure/repository.py`, `serialization.py` y `tables.py` traducen SQL y JSONB.
- Bootstrap compone el repositorio y las rutas explícitamente.
- El frontend separa `api.ts`, `types.ts`, `validation.ts`, biblioteca y editor.
- TanStack Query usa claves con usuario, organización y escenario; las páginas se cargan de forma diferida.

Esta separación mantiene responsabilidad única, ports acotados e inversión de dependencias. La evidencia por principio está en [ARCHITECTURE](../ARCHITECTURE.md#aplicación-de-clean-architecture-y-solid-en-el-checkpoint-6).

## Inventario exacto

Respecto a `a17e33d`: 24 archivos modificados y 13 creados; 0 eliminados.

### Modificados

- `README.md`
- `backend/app/bootstrap/application.py`
- `backend/app/bootstrap/authentication.py`
- `backend/app/scenarios/application/ports.py`
- `backend/app/scenarios/domain/models.py`
- `backend/app/scenarios/infrastructure/repository.py`
- `backend/app/scenarios/infrastructure/serialization.py`
- `backend/app/scenarios/infrastructure/tables.py`
- `backend/app/shared/http/session.py`
- `backend/tests/local_identity.py`
- `backend/tests/test_local_infrastructure.py`
- `backend/tests/test_scenario_domain.py`
- `backend/tests/test_scenario_integration.py`
- `docs/ARCHITECTURE.md`
- `docs/DATABASE.md`
- `docs/DOMAIN.md`
- `docs/PROGRESS.md`
- `docs/ROADMAP.md`
- `docs/SECURITY.md`
- `frontend/e2e/local-auth.ts`
- `frontend/src/app/layout/navigation.ts`
- `frontend/src/app/router.tsx`
- `frontend/src/shared/api/schema.d.ts`
- `frontend/src/shared/styles/base.css`

### Creados

- `backend/app/scenarios/api/__init__.py`
- `backend/app/scenarios/api/routes.py`
- `backend/app/scenarios/api/schemas.py`
- `backend/app/scenarios/application/builder.py`
- `backend/migrations/versions/c2a7d4e91b63_add_scenario_drafts.py`
- `docs/checkpoints/CHECKPOINT-6.md`
- `frontend/e2e/scenario-builder.spec.ts`
- `frontend/src/features/scenarios/ScenarioBuilderPage.tsx`
- `frontend/src/features/scenarios/ScenariosPage.tsx`
- `frontend/src/features/scenarios/api.ts`
- `frontend/src/features/scenarios/types.ts`
- `frontend/src/features/scenarios/validation.test.ts`
- `frontend/src/features/scenarios/validation.ts`

## Verificación automatizada

Ejecutada con Node 22.19.0, npm 11.19.1, Python 3.12.14 y el stack local real:

| Comando | Resultado |
| --- | --- |
| `npm run check` | PASS: lint, formato, tipos estrictos, 86 pruebas backend, 13 frontend y build PWA |
| `npm run db:migrate` | PASS: revisión `c2a7d4e91b63` aplicada |
| `npm run db:check` | PASS: ninguna operación Alembic pendiente |
| `npm run test:integration` | PASS: 20 pruebas reales; 86 ordinarias excluidas |
| `npm run test:e2e` | PASS: 18 pruebas en escritorio y Pixel 7 emulado |
| `npm run infra:verify` | PASS: persistencia tras recreación, 20 integraciones y worker queue round trip |
| `git diff --check` | PASS |

Las pruebas del checkpoint cubren borrador, estados, codecs, grafo inválido, conflicto de revisión, rechazo de publicación inválida, versión sellada inmutable, segunda versión, RLS, privilegios Data API y matriz de roles. Playwright crea una organización y un escenario, edita, guarda, previsualiza, publica y archiva en ambos tamaños.

## Validación manual

1. Con Docker Desktop activo, ejecutar `npm run dev:infra`, `npm run seed:local` y `npm run dev`.
2. Iniciar sesión con OrganizationAdmin y abrir `/app/scenarios`. Comprobar el vacío inicial y crear un escenario.
3. Editar título y descripción, brief público, perfil del prospecto, dificultad, un fact de cada capa SPIN, dependencias y una objeción. Guardar y recargar; los datos deben permanecer.
4. Crear una dependencia propia o un ciclo. Comprobar que aparece el problema y que publicar permanece bloqueado. Corregirlo y guardar.
5. Abrir Preview. Debe mostrar empresa, prospecto, producto y contexto público; no debe mostrar facts privados, dependencias, pesos, objeciones ni condiciones.
6. Publicar y aceptar la confirmación explícita. Debe aparecer estado `Published`, versión 1 y una huella de contenido.
7. Modificar el borrador, guardar y publicar de nuevo. Debe aparecer versión 2 y mantenerse la versión 1 con su fecha y hash anteriores.
8. Archivar. Guardar y publicar deben quedar bloqueados. Restaurar y comprobar que el escenario vuelve a estar disponible.
9. Entrar con SalesManager y confirmar que puede administrar y publicar. Con Coach y SDR, comprobar que aparece el catálogo pero no se abre el detalle privado. Con Candidate, comprobar que no obtiene el catálogo.
10. Repetir biblioteca, edición y preview a 320 px o en un móvil. No debe existir desbordamiento horizontal y Escenarios debe estar en la navegación inferior.
11. Confirmar en la pestaña de red que no hay llamadas a proveedores de IA ni endpoints de simulación.

Comprobación automatizada opcional antes de aprobar:

```powershell
npm run check
npm run db:check
npm run test:integration
$env:PEIN_E2E_CHANNEL = 'msedge'
npm run test:e2e
```

Al terminar:

```powershell
npm run infra:down
```

## Límites conocidos

- El constructor configura el grafo de dependencias. El modelo conserva condiciones tipadas complejas, pero los triggers y desbloqueos nuevos usan `always` hasta que una interfaz específica se justifique.
- Los presets de dificultad necesitan calibración con simulaciones reales.
- El catálogo no pagina todavía.
- Retención o borrado productivo de versiones selladas sigue pendiente de una operación privilegiada y auditada.
- El motor determinista y los resultados pertenecen al Checkpoint 7.

## Commit autorizado

```text
feat(scenarios): add scenario builder and version publishing
```
