# ADR-002 — Supabase local detrás de la API de negocio

Fecha: 2026-09-09. Estado: aceptado al validar el Checkpoint 0 e iniciar el Checkpoint 1 el 2026-09-09.

## Contexto

Se necesitan PostgreSQL, autenticación, objetos y herramientas locales reproducibles. Xavier pide Supabase local y prohíbe acceso React directo a tablas de negocio.

## Decisión

Usar Supabase CLI con Docker para PostgreSQL, Auth, Storage y Studio. React utiliza Auth para sesión y FastAPI para negocio. El backend verifica identidad y permisos actuales por organización. Los datos propios viven en un esquema no expuesto a Data API, con permisos mínimos, RLS y FK tenant.

SQLAlchemy async con psycopg accede a PostgreSQL; Alembic es dueño único de las migraciones de negocio. El ciclo de los esquemas gestionados de Supabase queda separado. Storage se encapsula en `StoragePort` para permitir S3, MinIO o Azure Blob posteriormente.

## Alternativas y consecuencias

Supabase desde React para CRUD sería más rápido, pero incumple la frontera solicitada y dispersa autorización. PostgreSQL/Auth/Storage separados aportarían control y más trabajo operativo local sin necesidad actual.

Se acepta dependencia operativa inicial de Supabase, con dependencia de dominio limitada. Cambiar Auth requerirá adaptar identidad externa, verificación y flujo de sesión; Storage queda intercambiable mediante contrato. No se guardan contraseñas propias ni service role en frontend.

El aislamiento de Data API usa separación de esquemas y privilegios; RLS añade controles de filas, no reemplaza esos permisos. Referencia: [seguridad de Data API](https://supabase.com/docs/guides/api/securing-your-api). Los detalles de JWT y retención se describen en [seguridad](../SECURITY.md).

## Validación posterior

Checkpoint 2: arranque reproducible y persistencia; comprobar versiones/CLI y notas de cambios antes de configurar. Checkpoint 3: sesiones y acceso cruzado. Antes de habilitar cualquier tabla: verificar privilegios, RLS y rol runtime. No se configura Supabase en el Checkpoint 0.
