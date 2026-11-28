"""HP deployment operations; no business logic or development provisioning changes."""

import argparse
import json
import os
from pathlib import Path
from uuid import UUID

import psycopg
from psycopg import sql


def connect():
    # Fixed Compose host/database: never accepts a remote administrative DSN.
    return psycopg.connect(
        host="db",
        port=5432,
        dbname="postgres",
        user="supabase_admin",
        password=os.environ["PEIN_DB_ADMIN_PASSWORD"],
        connect_timeout=10,
    )


def provision(connection):
    for role, variable in (
        ("supabase_auth_admin", "PEIN_AUTH_DB_PASSWORD"),
        ("authenticator", "PEIN_REST_DB_PASSWORD"),
        ("supabase_storage_admin", "PEIN_STORAGE_DB_PASSWORD"),
    ):
        connection.execute(
            sql.SQL("ALTER ROLE {} PASSWORD {}").format(
                sql.Identifier(role), sql.Literal(os.environ[variable])
            )
        )
    for role, variable in (
        ("pein_runtime", "PEIN_RUNTIME_DB_PASSWORD"),
        ("pein_migrator", "PEIN_MIGRATOR_DB_PASSWORD"),
        ("pein_worker", "PEIN_WORKER_DB_PASSWORD"),
    ):
        row = connection.execute(
            "SELECT rolsuper,rolcreatedb,rolcreaterole,rolreplication,rolbypassrls "
            "FROM pg_roles WHERE rolname=%s",
            (role,),
        ).fetchone()
        if row is None:
            connection.execute(sql.SQL("CREATE ROLE {}").format(sql.Identifier(role)))
        elif row != (False, False, False, False, False):
            raise RuntimeError("Unexpected elevated Pein role")
        connection.execute(
            sql.SQL("ALTER ROLE {} LOGIN NOINHERIT PASSWORD {}").format(
                sql.Identifier(role), sql.Literal(os.environ[variable])
            )
        )
        connection.execute(
            sql.SQL("GRANT CONNECT ON DATABASE postgres TO {}").format(
                sql.Identifier(role)
            )
        )
    connection.execute("GRANT CREATE ON DATABASE postgres TO pein_migrator")
    connection.execute(
        "CREATE SCHEMA IF NOT EXISTS pein_meta AUTHORIZATION pein_migrator"
    )
    connection.execute(
        "REVOKE ALL ON SCHEMA pein_meta FROM PUBLIC,anon,authenticated,service_role"
    )


def auth_access(connection):
    row = connection.execute(
        "SELECT pg_get_userbyid(relowner),relrowsecurity FROM pg_class "
        "WHERE oid='auth.sessions'::regclass"
    ).fetchone()
    if row is None or row[0] != "supabase_auth_admin":
        raise RuntimeError("Unexpected Auth session owner")
    connection.execute("ALTER TABLE auth.sessions ENABLE ROW LEVEL SECURITY")
    connection.commit()
    connection.execute(Path("/ops/pein-auth-access.sql").read_text(encoding="utf-8"))


def platform_role(connection, operation, profile):
    profile_id = UUID(profile)
    row = connection.execute(
        "SELECT 1 FROM pein.users p JOIN auth.users a ON a.id=p.auth_subject "
        "WHERE p.id=%s AND p.active AND a.email_confirmed_at IS NOT NULL",
        (profile_id,),
    ).fetchone()
    if row is None:
        raise RuntimeError("Active confirmed Pein profile required")
    if operation == "grant-superadmin":
        connection.execute(
            "INSERT INTO pein.platform_user_roles(user_id,role_code) "
            "VALUES(%s,'SuperAdmin') ON CONFLICT DO NOTHING",
            (profile_id,),
        )
    else:
        connection.execute(
            "DELETE FROM pein.platform_user_roles WHERE user_id=%s AND role_code='SuperAdmin'",
            (profile_id,),
        )


def verify(connection):
    head = connection.execute(
        "SELECT version_num FROM pein_meta.alembic_version"
    ).fetchall()
    tables = connection.execute(
        "SELECT count(*),count(*) FILTER (WHERE relrowsecurity AND relforcerowsecurity) "
        "FROM pg_class WHERE relnamespace='pein'::regnamespace AND relkind='r'"
    ).fetchone()
    if head != [("c7e8b4d2a190",)] or tables != (34, 31):
        raise RuntimeError("Unexpected migration head or RLS inventory")
    connection.execute("SET LOCAL ROLE pein_runtime")
    if connection.execute("SELECT count(*) FROM pein.organizations").fetchone() != (0,):
        raise RuntimeError("Runtime without tenant must not read organizations")
    print("Migration c7e8b4d2a190; 34 tables; 31 FORCE RLS; default-deny tenant: OK")


def inventory(connection):
    counts = {}
    for schema in ("pein", "auth", "storage"):
        tables = connection.execute(
            "SELECT tablename FROM pg_tables WHERE schemaname=%s ORDER BY tablename",
            (schema,),
        ).fetchall()
        for (table,) in tables:
            counts[schema + "." + table] = connection.execute(
                sql.SQL("SELECT count(*) FROM {}.{}").format(
                    sql.Identifier(schema), sql.Identifier(table)
                )
            ).fetchone()[0]
    print(json.dumps({"row_counts": counts}, sort_keys=True, indent=2))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "operation",
        choices=(
            "provision",
            "auth-access",
            "verify",
            "inventory",
            "grant-superadmin",
            "revoke-superadmin",
        ),
    )
    parser.add_argument("profile", nargs="?")
    arguments = parser.parse_args()
    try:
        with connect() as connection:
            if arguments.operation == "provision":
                provision(connection)
            elif arguments.operation == "auth-access":
                auth_access(connection)
            elif arguments.operation == "verify":
                verify(connection)
            elif arguments.operation == "inventory":
                inventory(connection)
                return
            else:
                platform_role(connection, arguments.operation, arguments.profile)
        print("HP operation completed: " + arguments.operation)
    except (
        psycopg.Error,
        OSError,
        ValueError,
        TypeError,
        RuntimeError,
        KeyError,
    ) as error:
        # DB errors may contain connection details or SQL values. Keep them local.
        raise SystemExit(
            "HP operation failed ("
            + type(error).__name__
            + "). Check configuration and service state."
        ) from None


if __name__ == "__main__":
    main()
