"""Preserve the exact ownership expression behind a security-invoker function.

Only simulations_hiring_read changes. PL/pgSQL prevents nested readers from
expanding this same ownership expression repeatedly during query planning.
"""

import importlib
import re

from alembic import op

revision = "38b6059b2ae1"
down_revision = "17ef5601ab82"
branch_labels = None
depends_on = None


def _original() -> str:
    prior = importlib.import_module(
        "migrations.versions.05ed5dbd5481_scope_candidate_start_visibility"
    )
    return f"({prior._bound()}) OR ({prior._starting()})"


def upgrade() -> None:
    expression = _original()
    for column, argument in (
        ("organization_id", "target_org"),
        ("participant_membership_id", "target_member"),
        ("scenario_version_id", "target_version"),
        ("coach_mode", "target_mode"),
        ("id", "target_id"),
    ):
        expression = expression.replace(f"simulations.{column}", argument)
        expression = re.sub(rf"(?<![\w.]){column}\b", argument, expression)
    op.execute(f"""CREATE FUNCTION pein.can_read_hiring_simulation(
      target_id uuid, target_org uuid, target_member uuid, target_version uuid, target_mode text
      ) RETURNS boolean LANGUAGE plpgsql STABLE SECURITY INVOKER
      SET search_path=pg_catalog,pein AS $$ BEGIN RETURN ({expression}); END $$""")
    signature = "pein.can_read_hiring_simulation(uuid,uuid,uuid,uuid,text)"
    op.execute(f"REVOKE ALL ON FUNCTION {signature} FROM PUBLIC,anon,authenticated,service_role")
    op.execute(f"GRANT EXECUTE ON FUNCTION {signature} TO pein_runtime")
    op.execute("""ALTER POLICY simulations_hiring_read ON pein.simulations USING (
      pein.can_read_hiring_simulation(id,organization_id,participant_membership_id,
        scenario_version_id,coach_mode))""")


def downgrade() -> None:
    op.execute(f"ALTER POLICY simulations_hiring_read ON pein.simulations USING ({_original()})")
    op.execute("DROP FUNCTION pein.can_read_hiring_simulation(uuid,uuid,uuid,uuid,text)")
