"""Explicit tenant-scoped metadata retention. Dry-run by default; no scheduler."""

import argparse
import json
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import delete, func, select

from app.bootstrap.async_runtime import run_async
from app.bootstrap.settings import Settings
from app.observability.infrastructure.tables import ai_runs
from app.shared.errors import InvalidInput
from app.shared.persistence.context import set_context
from app.shared.persistence.database import Database


async def prune(
    settings: Settings,
    organization: UUID,
    before: datetime,
    *,
    apply: bool = False,
) -> dict[str, object]:
    if before.tzinfo is None or before > datetime.now(UTC) - timedelta(days=30):
        raise InvalidInput("La poda sólo admite fechas con zona horaria de hace al menos 30 días.")
    if settings.migration_database_url is None:
        raise InvalidInput("Configura la conexión de mantenimiento, separada del runtime.")
    database = Database(settings.migration_database_url.get_secret_value())
    try:
        async with database.sessions() as session, session.begin():
            await set_context(session, organization_id=str(organization))
            predicate = (ai_runs.c.organization_id == organization, ai_runs.c.created_at < before)
            eligible = int(
                await session.scalar(select(func.count()).select_from(ai_runs).where(*predicate))
                or 0
            )
            removed = 0
            if apply:
                selected = (
                    select(ai_runs.c.id)
                    .where(*predicate)
                    .order_by(ai_runs.c.created_at, ai_runs.c.id)
                    .limit(1000)
                )
                # DELETE locks its bounded target itself. SELECT FOR UPDATE would require
                # an UPDATE RLS policy, which an append-only history deliberately lacks.
                identifiers = await session.scalars(
                    delete(ai_runs)
                    .where(ai_runs.c.organization_id == organization, ai_runs.c.id.in_(selected))
                    .returning(ai_runs.c.id)
                )
                removed = len(identifiers.all())
            return {
                "organization_id": str(organization),
                "before": before.isoformat(),
                "dry_run": not apply,
                "eligible": eligible,
                "deleted": removed,
                "batch_limit": 1000,
            }
    finally:
        await database.close()


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Poda acotada de metadatos IA privados, sin borrar negocio."
    )
    parser.add_argument("--organization-id", type=UUID, required=True)
    parser.add_argument(
        "--before", type=datetime.fromisoformat, default=datetime.now(UTC) - timedelta(days=30)
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Aplicar como máximo 1000 eliminaciones; por defecto sólo contar.",
    )
    args = parser.parse_args()
    try:
        result = run_async(prune(Settings(), args.organization_id, args.before, apply=args.apply))
    except Exception:
        parser.exit(
            2, "No se pudo completar el mantenimiento. Revisa fecha, organización y permisos.\n"
        )
    print(json.dumps(result))


if __name__ == "__main__":
    main()
