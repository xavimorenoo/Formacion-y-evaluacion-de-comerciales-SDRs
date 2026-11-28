# Checkpoint 3 — Identity, Organizations y RBAC

Fecha de cierre técnico: 2026-09-16. Estado: implementado, verificado y validado manualmente por Xavier; commit e inicio del Checkpoint 4 autorizados. No se ha realizado un despliegue.

## Alcance entregado

- Registro, confirmación de correo, login y logout mediante Supabase Auth local.
- Verificación backend de JWT HS256/RS256/ES256, issuer, audience, tiempos, sujeto y sesión activa; JWKS con caché y rotación.
- Perfil interno creado bajo demanda, editable por su titular y desvinculado de metadatos de rol de Auth.
- Organizaciones, membresías, roles, permisos, reglas Candidate/plantilla y protección del último administrador.
- Rol global `SuperAdmin`, aprovisionado fuera de la UI tenant, con acceso de soporte explícito y auditado.
- RLS activada y forzada, contexto SQL local por transacción y acceso mínimo a `auth.sessions`.
- UI responsive mínima de login, registro, cuenta, organización, miembros y soporte.
- Tipos frontend generados desde OpenAPI, datos demo idempotentes y comandos administrativos locales.

## Contrato HTTP incorporado

| Método y ruta | Uso |
| --- | --- |
| `GET /v1/auth/config` | URL y clave pública de Supabase Auth |
| `GET /v1/me` | Perfil, rol global y organizaciones del usuario |
| `PATCH /v1/me` | Cambiar nombre visible |
| `GET /v1/organizations` | Organizaciones activas del usuario |
| `POST /v1/organizations` | Crear organización y membresía administradora |
| `GET /v1/organizations/{id}` | Contexto autorizado y permisos |
| `PATCH /v1/organizations/{id}` | Cambiar nombre con permiso |
| `GET /v1/organizations/{id}/members` | Listar miembros autorizados |
| `POST /v1/organizations/{id}/members` | Añadir un perfil existente |
| `PATCH /v1/organizations/{id}/members/{member_id}` | Roles y activación de membresía |
| `POST /v1/support/organizations/{id}` | Acceso explícito de soporte global |

Las respuestas bajo `/v1` usan `Cache-Control: no-store`. Los errores exponen un código seguro y el `request_id`, sin SQL ni secretos.

## Persistencia y autorización

La revisión `0567f5deb904`, posterior a `a4fca9b1eb7d`, crea nueve tablas en `pein`: `permissions`, `roles`, `role_permissions`, `users`, `organizations`, `platform_user_roles`, `audit_events`, `organization_memberships` y `membership_roles`. Si se ejecuta un downgrade, elimina solo esas estructuras en orden inverso.

Los catálogos contienen los roles de organización `OrganizationAdmin`, `SalesManager`, `Coach`, `SDR` y `Candidate`, el rol de plataforma `SuperAdmin`, y los permisos `organization.read`, `organization.update`, `members.read`, `members.manage`, `audit.read` y `platform.support`.

Cada petición autenticada usa una sola `AsyncSession`. El backend valida el bearer, confirma que `auth.sessions` conserva el par sesión/usuario, resuelve el perfil y establece variables `SET LOCAL`. La autorización de aplicación vuelve a comprobar membresía y permisos. Las consultas del repositorio incluyen predicados tenant y RLS fuerza la misma frontera. Al terminar la transacción el pool no conserva el contexto.

## Decisiones

1. **Sesión en memoria.** Supabase JS usa `persistSession: false`; recargar requiere login. Evita guardar bearer tokens en almacenamiento persistente antes de revisar una alternativa HttpOnly.
2. **Roles fuera de Auth.** Ni `user_metadata`, `app_metadata` ni claims de rol autorizan. PostgreSQL es la fuente actual y permite revocación inmediata.
3. **Una transacción por petición.** Identidad, contexto tenant, cambio e auditoría comparten el mismo límite atómico.
4. **RLS más política de aplicación.** RLS limita el impacto de un error de consulta; los casos de uso mantienen permisos y reglas de dominio legibles.
5. **Soporte global explícito.** `SuperAdmin` no se hereda desde una organización ni se concede desde su UI. Cada acceso selecciona una organización y crea un evento.
6. **Bloqueos para invariantes.** La organización y la membresía se bloquean antes de cambios administrativos para impedir eliminar simultáneamente a los últimos administradores.
7. **Ports concretos.** Identity y Organizations dependen de interfaces orientadas a casos de uso. No hay repositorio genérico ni módulos futuros vacíos.
8. **Semilla privada y reanudable.** Las contraseñas aleatorias viven en `.cache/demo-accounts.json`, ignorado, y el proceso puede repetirse sin duplicar organizaciones o membresías.
9. **Manual completo en el Checkpoint 25.** El roadmap ya asignaba allí `docs/INSTALLATION_AND_USER_GUIDE.md`. Esta fase documenta solo el acceso y la administración local que ya existen.

## Inventario exacto

Respecto a `75ef035`: 26 archivos modificados y 62 creados; 0 eliminados.

### Modificados

- `.env.example`
- `README.md`
- `backend/app/bootstrap/application.py`
- `backend/app/bootstrap/infrastructure.py`
- `backend/app/bootstrap/settings.py`
- `backend/app/shared/http/request_context.py`
- `backend/migrations/env.py`
- `backend/pyproject.toml`
- `backend/tests/test_local_infrastructure.py`
- `backend/tests/test_settings.py`
- `backend/uv.lock`
- `docs/ARCHITECTURE.md`
- `docs/DATABASE.md`
- `docs/PROGRESS.md`
- `docs/ROADMAP.md`
- `docs/SECURITY.md`
- `frontend/package.json`
- `frontend/src/app/router.tsx`
- `frontend/src/pages/StatusPage.tsx`
- `frontend/src/shared/styles/base.css`
- `infra/README.md`
- `infra/supabase/config.toml`
- `package-lock.json`
- `package.json`
- `scripts/infra.mjs`
- `scripts/tasks.mjs`

### Creados

- `backend/app/bootstrap/authentication.py`
- `backend/app/bootstrap/export_openapi.py`
- `backend/app/bootstrap/metadata.py`
- `backend/app/bootstrap/seed_local.py`
- `backend/app/identity/__init__.py`
- `backend/app/identity/api/__init__.py`
- `backend/app/identity/api/routes.py`
- `backend/app/identity/application/__init__.py`
- `backend/app/identity/application/platform.py`
- `backend/app/identity/application/ports.py`
- `backend/app/identity/application/profile.py`
- `backend/app/identity/domain/__init__.py`
- `backend/app/identity/domain/models.py`
- `backend/app/identity/infrastructure/__init__.py`
- `backend/app/identity/infrastructure/jwks.py`
- `backend/app/identity/infrastructure/platform.py`
- `backend/app/identity/infrastructure/supabase_identity.py`
- `backend/app/identity/infrastructure/tables.py`
- `backend/app/identity/infrastructure/users.py`
- `backend/app/organizations/__init__.py`
- `backend/app/organizations/api/__init__.py`
- `backend/app/organizations/api/routes.py`
- `backend/app/organizations/api/schemas.py`
- `backend/app/organizations/application/__init__.py`
- `backend/app/organizations/application/members.py`
- `backend/app/organizations/application/organizations.py`
- `backend/app/organizations/application/ports.py`
- `backend/app/organizations/application/support.py`
- `backend/app/organizations/domain/__init__.py`
- `backend/app/organizations/domain/authorization.py`
- `backend/app/organizations/domain/models.py`
- `backend/app/organizations/domain/roles.py`
- `backend/app/organizations/infrastructure/__init__.py`
- `backend/app/organizations/infrastructure/repository.py`
- `backend/app/organizations/infrastructure/tables.py`
- `backend/app/shared/errors.py`
- `backend/app/shared/http/errors.py`
- `backend/app/shared/http/session.py`
- `backend/app/shared/persistence/context.py`
- `backend/migrations/versions/0567f5deb904_add_identity_organizations_and_rbac.py`
- `backend/tests/local_identity.py`
- `backend/tests/test_asymmetric_identity.py`
- `backend/tests/test_authorization.py`
- `backend/tests/test_identity_integration.py`
- `backend/tests/test_supabase_identity.py`
- `docs/checkpoints/CHECKPOINT-3.md`
- `frontend/e2e/identity.spec.ts`
- `frontend/e2e/local-auth.ts`
- `frontend/src/features/account/AccountPage.tsx`
- `frontend/src/features/account/MembersPanel.tsx`
- `frontend/src/features/account/OrganizationPanel.tsx`
- `frontend/src/features/account/ProfilePanel.tsx`
- `frontend/src/features/account/SupportPanel.tsx`
- `frontend/src/features/account/types.ts`
- `frontend/src/features/auth/AuthLayout.tsx`
- `frontend/src/features/auth/LoginPage.test.tsx`
- `frontend/src/features/auth/LoginPage.tsx`
- `frontend/src/features/auth/context.ts`
- `frontend/src/shared/api/client.ts`
- `frontend/src/shared/api/schema.d.ts`
- `infra/pein-auth-access.sql`
- `scripts/admin-local.mjs`

## Verificación automatizada

Ejecutada con Node 22.19.0, npm 11.19.1, Python 3.12.14, uv 0.12.11, Supabase CLI 2.117.0 y Docker Desktop:

| Comando | Resultado |
| --- | --- |
| `npm run check` | PASS: lint, formato, tipos estrictos, 43 tests backend, 11 frontend y build |
| `npm run api:types` | PASS: OpenAPI exportado y tipos frontend sincronizados |
| `npm run db:check` | PASS: sin operaciones Alembic pendientes |
| `npm run test:integration` | PASS: 13 casos, 43 unitarios excluidos |
| `npm run infra:verify` | PASS: persistencia, reprovisión, integración y worker |
| `npm run test:e2e` | PASS: 12 casos en escritorio y Pixel 7 |
| `npm run seed:local` dos veces | PASS: dos organizaciones, seis membresías, sin duplicados ni sesiones activas |
| `git diff --check` | PASS |

La suite de integración cubre login/logout real y revocación de sesión; aislamiento por ID, cabecera y escritura; matriz de roles; aislamiento Candidate; revocación de membresía; último administrador y dos desactivaciones concurrentes; soporte global auditado; RLS sin contexto y tras reutilizar pool; lectura denegada de secretos Auth; y salud de los servicios.

Playwright cubre registro con correo real en Mailpit, login, perfil, creación de organización, recarga que exige login, logout y credenciales inválidas en escritorio y móvil. La inspección visual se realizó en 1365×900 y 412×839. El navegador integrado falló antes de abrir la app por una instalación local incompleta de `kernel.js`; la validación continuó con Edge mediante Playwright, como exige la especificación.

## Ejecución local

```powershell
npm run setup
npm run dev:infra
npm run dev
```

Abrir:

- App: [http://127.0.0.1:5173/login](http://127.0.0.1:5173/login)
- Mailpit: [http://127.0.0.1:15424](http://127.0.0.1:15424)
- OpenAPI: [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)

Datos preparados opcionales, con API activa:

```powershell
npm run seed:local
Get-Content -LiteralPath .cache/demo-accounts.json
```

El segundo comando muestra credenciales privadas locales. No copiar su contenido a incidencias, commits o documentación.

## Validación manual

1. Entrar en `/login`, registrar una cuenta y comprobar que la interfaz no revela si un error de autenticación corresponde a correo o contraseña.
2. Abrir Mailpit, seguir el enlace de confirmación e iniciar sesión. Confirmar que `/account` muestra el perfil y su UUID.
3. Cambiar el nombre visible, crear una organización y volver a seleccionarla.
4. Recargar la página. Debe volver a login porque la sesión no persiste; iniciar sesión otra vez y comprobar que la organización permanece.
5. Registrar y confirmar una segunda cuenta. Copiar su UUID y, con `OrganizationAdmin`, añadirla primero como `SDR`.
6. Iniciar sesión con la segunda cuenta: puede abrir su organización, pero no administrar miembros. Cambiarla a `Candidate` desde la cuenta administradora y comprobar el mismo aislamiento.
7. Intentar combinar `Candidate` con `SDR`: la API debe rechazarlo. Intentar retirar o desactivar al único `OrganizationAdmin`: también debe rechazarlo.
8. Crear otro administrador, desactivar una membresía y verificar que deja de autorizar de inmediato.
9. Copiar el UUID de un perfil confirmado y ejecutar:

   ```powershell
   npm run admin:local -- grant-superadmin UUID_DEL_PERFIL
   ```

   Volver a iniciar sesión con ese usuario, abrir el panel de soporte y seleccionar explícitamente la organización. Un `OrganizationAdmin` normal no debe ver ese panel ni poder conceder el rol.
10. Ejecutar `revoke-superadmin`, volver a iniciar sesión y comprobar que el panel desaparece.
11. Cerrar sesión y comprobar que la llamada protegida no se autoriza con el token anterior.
12. Verificar la experiencia tanto con ancho de escritorio como de móvil, foco visible, labels, mensajes de carga/error y ausencia de desbordamiento horizontal.

Al acabar:

```powershell
npm run infra:down
```

## Límites conocidos

- La persistencia de sesión entre recargas se ha excluido deliberadamente. Su alternativa requiere una decisión sobre cookies HttpOnly y CSRF.
- El alta de miembros usa el UUID de un perfil ya confirmado. Invitaciones, caducidad y onboarding pertenecen al Checkpoint 16.
- Recuperación de contraseña, app shell, PWA e instalación de usuario aún no existen; sus fases están en el roadmap.
- La red de Docker Desktop de este equipo publica puertos Supabase en `0.0.0.0` y `::` pese a la configuración de loopback. Usar una red local de confianza y detener el stack al terminar.
- `admin:local` y `seed:local` están intencionadamente fijados al stack local; no son mecanismos de administración de producción.

## Commit recomendado

```text
feat(auth): add organizations authentication and RBAC
```

Validación manual recibida y commit autorizado por Xavier el 2026-09-16.
