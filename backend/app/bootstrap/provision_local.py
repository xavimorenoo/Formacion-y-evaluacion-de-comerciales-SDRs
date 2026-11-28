"""Provision roles only in the explicitly selected local Supabase database."""

import os
from urllib.parse import urlsplit

import psycopg
from psycopg import sql

from app.bootstrap.async_runtime import run_async
from app.bootstrap.settings import Settings


async def provision() -> None:
    admin_url = os.environ["PEIN_LOCAL_ADMIN_DATABASE_URL"]
    parsed = urlsplit(admin_url)
    if (
        parsed.hostname not in {"127.0.0.1", "localhost"}
        or parsed.port != 15432
        or parsed.path != "/postgres"
        or parsed.query
    ):
        raise ValueError("Provisioning is restricted to local Supabase on port 15432")
    settings = Settings()
    if settings.database_url is None or settings.migration_database_url is None:
        raise ValueError("Generate the local environment before provisioning")
    targets = [
        (urlsplit(settings.database_url.get_secret_value()), "pein_runtime"),
        (urlsplit(settings.migration_database_url.get_secret_value()), "pein_migrator"),
    ]
    if settings.worker_database_url is None:
        raise ValueError("Generate the dedicated worker environment before provisioning")
    targets.append((urlsplit(settings.worker_database_url.get_secret_value()), "pein_worker"))
    for target, role in targets:
        if (
            target.scheme != "postgresql+psycopg"
            or target.hostname not in {"127.0.0.1", "localhost"}
            or target.port != 15432
            or target.path != "/postgres"
            or target.query
            or target.username != role
            or not target.password
        ):
            raise ValueError("Provisioning requires the dedicated Pein roles on local Supabase")
    async with await psycopg.AsyncConnection.connect(admin_url, autocommit=True) as connection:
        for target, role in targets:
            found = await connection.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (role,))
            if await found.fetchone() is None:
                await connection.execute(sql.SQL("CREATE ROLE {}").format(sql.Identifier(role)))
            privileges = await connection.execute(
                "SELECT rolsuper, rolcreatedb, rolcreaterole, rolreplication, rolbypassrls "
                "FROM pg_roles WHERE rolname = %s",
                (role,),
            )
            if await privileges.fetchone() != (False, False, False, False, False):
                raise ValueError("The local Pein role has unexpected elevated privileges")
            await connection.execute(
                sql.SQL("ALTER ROLE {} LOGIN NOINHERIT PASSWORD {}").format(
                    sql.Identifier(role), sql.Literal(target.password)
                )
            )
            await connection.execute(
                sql.SQL("GRANT CONNECT ON DATABASE postgres TO {}").format(sql.Identifier(role))
            )
        await connection.execute("GRANT CREATE ON DATABASE postgres TO pein_migrator")
    migration_url = settings.migration_database_url.get_secret_value().replace(
        "postgresql+psycopg://", "postgresql://", 1
    )
    async with await psycopg.AsyncConnection.connect(migration_url, autocommit=True) as connection:
        await connection.execute("CREATE SCHEMA IF NOT EXISTS pein_meta")
        await connection.execute(
            "REVOKE ALL ON SCHEMA pein_meta FROM PUBLIC, anon, authenticated, service_role"
        )
    print("Local PostgreSQL roles and migration namespace are ready.")


if __name__ == "__main__":
    run_async(provision())
