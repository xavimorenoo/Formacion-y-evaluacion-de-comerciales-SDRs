"""Provision one local assignment for manual QA through local administrator tooling."""

import argparse
import os
import subprocess
from asyncio import to_thread
from uuid import UUID, uuid4

from app.bootstrap.async_runtime import run_async
from app.bootstrap.settings import Settings


async def assign(
    organization: UUID, participant: UUID, version: UUID, actor: UUID, due_days: int = 7
) -> UUID:
    if Settings().supabase_url != "http://127.0.0.1:15421" or not 1 <= due_days <= 365:
        raise ValueError("This command requires local Pein and due-days between 1 and 365")
    # Arguments are validated UUIDs/integers. No secrets, user strings or shell interpolation.
    assignment_id = uuid4()
    statement = f"""BEGIN;
      DO $check$ BEGIN
        IF NOT EXISTS (SELECT 1 FROM pein.organization_memberships
          WHERE organization_id = '{organization}' AND id = '{participant}' AND active)
          OR NOT EXISTS (SELECT 1 FROM pein.organization_memberships m
            JOIN pein.membership_roles r ON r.organization_id = m.organization_id
            AND r.membership_id = m.id WHERE m.organization_id = '{organization}'
            AND m.id = '{actor}' AND m.active
            AND r.role_code IN ('OrganizationAdmin', 'SalesManager'))
          OR NOT EXISTS (SELECT 1 FROM pein.scenario_versions
            WHERE organization_id = '{organization}' AND id = '{version}' AND sealed)
        THEN RAISE EXCEPTION 'Require active memberships, manager/admin and sealed version';
        END IF;
      END $check$;
      INSERT INTO pein.scenario_assignments
        (id, organization_id, participant_membership_id, scenario_version_id,
         assigned_by, assigned_at, due_at)
      SELECT '{assignment_id}', '{organization}', '{participant}', '{version}',
        '{actor}', now(), now() + interval '{due_days} days'
      WHERE NOT EXISTS (SELECT 1 FROM pein.scenario_assignments
        WHERE organization_id = '{organization}' AND participant_membership_id = '{participant}'
        AND scenario_version_id = '{version}' AND cancelled_at IS NULL);
      SELECT id FROM pein.scenario_assignments WHERE organization_id = '{organization}'
        AND participant_membership_id = '{participant}' AND scenario_version_id = '{version}'
        AND cancelled_at IS NULL ORDER BY assigned_at DESC, id DESC LIMIT 1;
      COMMIT;"""
    result = await to_thread(
        subprocess.run,
        [
            "docker",
            "exec",
            "-i",
            "supabase_db_pein-local",
            "psql",
            "-U",
            "supabase_admin",
            "-d",
            "postgres",
            "-v",
            "ON_ERROR_STOP=1",
            "-Atq",
        ],
        input=statement,
        text=True,
        capture_output=True,
        check=True,
        creationflags=0x08000000 if os.name == "nt" else 0,
    )
    return UUID(result.stdout.strip())


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ("organization", "participant", "scenario-version", "assigned-by"):
        parser.add_argument("--" + flag, type=UUID, required=True)
    parser.add_argument("--due-days", type=int, default=7)
    args = parser.parse_args()
    print(
        run_async(
            assign(
                args.organization,
                args.participant,
                args.scenario_version,
                args.assigned_by,
                args.due_days,
            )
        )
    )


if __name__ == "__main__":
    main()
