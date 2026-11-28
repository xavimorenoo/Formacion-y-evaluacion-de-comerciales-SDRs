"""Alembic operates on Pein schemas only, through a separate migration role."""

from logging.config import fileConfig

from alembic import context
from alembic.runtime.environment import NameFilterParentNames, NameFilterType
from sqlalchemy import Table, pool
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.schema import SchemaItem

from app.bootstrap.async_runtime import run_async
from app.bootstrap.metadata import metadata
from app.bootstrap.settings import Settings

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)
settings = Settings()
if settings.migration_database_url is None:
    raise ValueError("Run npm run dev:infra to configure the local migration connection")
url = settings.migration_database_url.get_secret_value()


def include_name(
    name: str | None, type_: NameFilterType, parent_names: NameFilterParentNames
) -> bool:
    if type_ == "schema":
        return name == "pein"
    return parent_names.get("schema_name") == "pein"


def migrate(connection: Connection) -> None:
    context.configure(
        connection=connection,
        target_metadata=metadata,
        version_table_schema="pein_meta",
        include_schemas=True,
        include_name=include_name,
        include_object=include_object,
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def include_object(
    obj: SchemaItem,
    name: str | None,
    type_: str,
    reflected: bool,
    compare_to: SchemaItem | None,
) -> bool:
    return not isinstance(obj, Table) or obj.schema == "pein"


async def migrate_online() -> None:
    engine = create_async_engine(url, poolclass=pool.NullPool, hide_parameters=True)
    try:
        async with engine.connect() as connection:
            await connection.run_sync(migrate)
    finally:
        await engine.dispose()


if context.is_offline_mode():
    context.configure(
        url=url,
        target_metadata=metadata,
        literal_binds=True,
        version_table_schema="pein_meta",
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()
else:
    run_async(migrate_online())
