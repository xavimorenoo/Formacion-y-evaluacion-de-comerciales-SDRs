# Checkpoint 5 — Scenario domain

Fecha de cierre técnico y validación manual: 2026-09-17. Estado: aprobado por Xavier; commit e inicio del Checkpoint 6 autorizados.

## Alcance entregado

- Catálogo tenant de `ProspectPersona`, con perfil reutilizable, archivo lógico y rasgos acotados.
- `Scenario` como identidad estable y `ScenarioVersion` como paquete publicado inmutable.
- `PublicBrief` con empresa, sector, web, empleados, país, prospecto, cargo, descripción, producto, información pública atribuible y contexto.
- Facts con clave estable, capa SPIN, peso, categoría, ruido, visibilidad, divulgación permitida, condición de desbloqueo y contradicción pública.
- Dependencias dirigidas con procedencia requerida `DISCOVERED` o `REVEALED`.
- Objeciones configurables con trigger, resolución, respuestas permitidas y prioridad.
- Dificultad efectiva con presets `EASY`, `MEDIUM`, `HARD` y valores personalizados; información pública, paciencia, presión temporal ilimitada o de 3/5/10 minutos, resistencia, profundidad, objeciones, umbral, ruido y mínimo de facts desbloqueables.
- Lenguaje de condiciones tipado: `always`, `all`, `any`, estado, fact descubierto/revelado, objeción resuelta, pregunta relevante y error ausente.
- Persistencia SQLAlchemy Core y revisión Alembic con seis tablas, FK tenant, checks, índices, RLS y sellado mediante triggers.
- Permisos `scenario.read`, `scenario.manage` y `scenario.publish` integrados con los roles existentes.

No se han incorporado API, formulario, preview, publicación desde UI, reglas del motor, simulación ni IA.

## Invariantes del dominio

`ScenarioVersion` es una dataclass congelada. Al construirla canoniza facts, dependencias y objeciones, valida todo el agregado y calcula `content_hash` sobre JSON canónico. La huella no depende del orden de entrada, ID de la versión, autor ni fecha, pero cambia al modificar la verdad sellada.

La publicación rechaza:

- versión o schema version no positivos y fechas sin zona horaria;
- facts u objeciones con claves o IDs duplicados;
- ausencia de un fact privado puntuable;
- facts públicos que puntúen, no sean siempre visibles o usen divulgación privada;
- facts de ruido con peso y facts privados puntuables con peso cero;
- condiciones con referencias inexistentes, árboles de más de seis niveles o cincuenta nodos y grupos de menos de dos ramas;
- dependencias propias, repetidas, a otro paquete o cíclicas;
- contradicciones cuyo origen sea público o cuyo destino no sea un fact público de la misma versión;
- objeciones que se declaren resueltas por sí mismas, repitan respuestas o excedan su prioridad;
- ruido, objeciones, facts desbloqueables o profundidad del grafo incompatibles con la dificultad efectiva;
- URLs no HTTP(S), texto sin normalizar, rasgos fuera de 0-100 y tiempos distintos de 3/5/10 minutos o ilimitado.

El codec de condiciones solo reconoce el vocabulario anterior. Los JSONB son datos estructurados; no se evalúan como Python, SQL ni expresiones de plantilla.

## Persistencia y sellado

La revisión `8c31f4a2d9e7`, posterior a `0567f5deb904`, crea:

1. `prospect_personas`;
2. `scenarios`;
3. `scenario_versions`;
4. `scenario_facts`;
5. `scenario_fact_dependencies`;
6. `scenario_objections`.

`SqlScenarios.publish` inserta la cabecera con `sealed = false`, materializa todos los hijos y cambia el marcador a `true` en la misma transacción. El constraint trigger diferido `require_scenario_version_seal` revisa el estado final al confirmar y exige al menos un fact privado puntuable. Los triggers `guard_sealed_*` impiden cambiar o borrar la cabecera y añadir, editar o borrar hijos después del sellado.

La revisión incremental `9b67e2ac41f0` endurece esas funciones sin recrear tablas ni borrar datos: si RLS oculta la versión al trigger, la operación se rechaza en lugar de interpretar la ausencia como permiso. Se añadió después de que la primera revisión ya estuviera aplicada localmente, preservando una historia Alembic no destructiva.

Las FK compuestas mantienen organización y versión en cada relación. La dependencia usa dos FK al mismo paquete; la contradicción se limita por FK a un fact de la misma versión. El dominio completa las reglas que una FK no puede expresar, como exigir que ese destino sea público y comprobar ciclos.

El hash persistido se recalcula al hidratar una versión. Una diferencia produce `Conflict` en vez de entregar contenido potencialmente alterado.

## Autorización y aislamiento

| Rol | Leer catálogo | Gestionar escenario/persona | Publicar versión |
| --- | --- | --- | --- |
| OrganizationAdmin | Sí | Sí | Sí |
| SalesManager | Sí | Sí | Sí |
| Coach | Sí | No | No |
| SDR | Sí | No | No |
| Candidate | No | No | No |

Las seis tablas nuevas tienen RLS activada y forzada. Los repositorios fijan `user_id`, `organization_id` y flags de capacidad con `SET LOCAL`; cada política comprueba organización y permiso. `anon`, `authenticated` y `service_role` no tienen privilegios sobre estas tablas ni uso del schema privado. `pein_runtime` recibe SELECT y solo el INSERT/UPDATE necesario para catálogo y ensamblado; no puede borrar ni desellar.

La variable `app.allow_sealed_scenario_cleanup` solo tiene efecto para un rol distinto de `pein_runtime`. Permite que el fixture privilegiado borre datos efímeros después de una prueba. No es una operación de producto ni una vía disponible mediante Data API o FastAPI. La retención productiva requerirá un caso de uso privilegiado y auditado posterior.

## Clean Architecture y SOLID

`prospects/domain` posee la persona reutilizable. `scenarios/domain` posee el paquete sellado y depende solo de ese valor de dominio y de errores compartidos. `application/ports.py` define un contrato pequeño por agregado. `infrastructure` contiene tablas, codecs JSONB y repositorios SQL. Bootstrap registra metadata; no contiene reglas de negocio.

Esta separación permite que el builder coordine ambos catálogos en el siguiente checkpoint sin hacer depender el dominio de FastAPI o SQLAlchemy. También evita un repositorio genérico y separa la edición futura de personas de la publicación de versiones. La evidencia por principio está en [ARCHITECTURE](../ARCHITECTURE.md#aplicación-de-clean-architecture-y-solid-en-el-checkpoint-5).

## Inventario exacto

Respecto a `7fc0c33`: 12 archivos modificados y 23 creados; 0 eliminados.

### Modificados

- `README.md`
- `backend/app/bootstrap/metadata.py`
- `backend/app/organizations/domain/roles.py`
- `backend/tests/local_identity.py`
- `backend/tests/test_authorization.py`
- `backend/tests/test_local_infrastructure.py`
- `docs/ARCHITECTURE.md`
- `docs/DATABASE.md`
- `docs/DOMAIN.md`
- `docs/PROGRESS.md`
- `docs/ROADMAP.md`
- `docs/SECURITY.md`

### Creados

- `backend/app/prospects/__init__.py`
- `backend/app/prospects/application/__init__.py`
- `backend/app/prospects/application/ports.py`
- `backend/app/prospects/domain/__init__.py`
- `backend/app/prospects/domain/models.py`
- `backend/app/prospects/infrastructure/__init__.py`
- `backend/app/prospects/infrastructure/repository.py`
- `backend/app/prospects/infrastructure/tables.py`
- `backend/app/scenarios/__init__.py`
- `backend/app/scenarios/application/__init__.py`
- `backend/app/scenarios/application/ports.py`
- `backend/app/scenarios/domain/__init__.py`
- `backend/app/scenarios/domain/conditions.py`
- `backend/app/scenarios/domain/models.py`
- `backend/app/scenarios/infrastructure/__init__.py`
- `backend/app/scenarios/infrastructure/repository.py`
- `backend/app/scenarios/infrastructure/serialization.py`
- `backend/app/scenarios/infrastructure/tables.py`
- `backend/migrations/versions/8c31f4a2d9e7_add_sealed_scenario_domain.py`
- `backend/migrations/versions/9b67e2ac41f0_harden_scenario_seal_guards.py`
- `backend/tests/test_scenario_domain.py`
- `backend/tests/test_scenario_integration.py`
- `docs/checkpoints/CHECKPOINT-5.md`

## Verificación automatizada

Ejecutada con Node 22.19.0, npm 11.19.1, Python 3.12.14 y el stack local real:

| Comando | Resultado |
| --- | --- |
| `npm run lint` | PASS: Ruff y ESLint sin avisos |
| `npm run format:check` | PASS: Ruff format y Prettier |
| `npm run typecheck` | PASS: mypy estricto sobre 102 archivos y TypeScript estricto |
| `npm run test` | PASS: 83 pruebas backend ordinarias y 11 frontend |
| `npm run build` | PASS: frontend y PWA sin cambios funcionales en esta fase |
| `npm run db:migrate` | PASS: revisiones `8c31f4a2d9e7` y `9b67e2ac41f0` aplicadas |
| `npm run db:check` | PASS: ninguna operación Alembic pendiente |
| `npm run test:integration` | PASS: 15 pruebas reales, incluidas 2 de escenarios |
| `npm run infra:verify` | PASS: salud y persistencia de PostgreSQL, Redis y Storage tras recreación |
| `git diff --check` | PASS |

Las 40 pruebas ordinarias añadidas o ampliadas para esta fase cubren condiciones, snapshots, dificultad, facts, dependencias, ciclos, contradicciones, objeciones, hash, inmutabilidad y permisos. Las integraciones prueban round trip completo, aislamiento tenant, denegación sin capacidad, FK cruzada, mutación sellada, commit abierto/vacío, RLS forzada y privilegios Data API.

## Validación manual

1. Con Docker Desktop activo, ejecutar `npm run dev:infra`. Debe aplicar o reconocer la revisión `9b67e2ac41f0` sin error.
2. Ejecutar `npm run db:check`. Debe terminar con `No new upgrade operations detected.`
3. Ejecutar `npm run test:integration`. Deben pasar las 15 pruebas, incluidas las dos de `test_scenario_integration.py`.
4. Abrir Supabase Studio en [http://127.0.0.1:15423](http://127.0.0.1:15423) y confirmar las seis tablas nuevas en el schema `pein` y la revisión actual en `pein_meta.alembic_version`.
5. Revisar que `scenario_versions` contiene `content_hash`, `schema_version` y `sealed`; `scenario_facts` contiene SPIN, peso, flags, condición y contradicción; dependencias y objeciones llevan `organization_id` y `scenario_version_id`.
6. Iniciar la app con `npm run dev`, entrar con un usuario local y abrir `/app/scenarios`. Debe seguir mostrando el placeholder de Escenarios: esta fase no anticipa la UI del Checkpoint 6.
7. Confirmar que no aparecen claves de IA, llamadas a proveedores, datos ficticios de escenarios ni nuevas rutas HTTP/WebSocket.

Al terminar:

```powershell
npm run infra:down
```

## Límites conocidos

- El Checkpoint 5 ofrece dominio y persistencia interna; los usuarios no crean escenarios hasta el builder del Checkpoint 6.
- Los presets de dificultad son explícitos y versionados, pero todavía no están calibrados con resultados reales.
- La validación de rutas de éxito y fracaso espera a que existan reglas del motor en el Checkpoint 7.
- No existe todavía un caso de uso productivo de eliminación por retención para contenido sellado.

## Commit autorizado

```text
feat(scenarios): implement sealed scenario domain model
```
