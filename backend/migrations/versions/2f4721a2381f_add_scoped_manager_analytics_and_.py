"""add scoped manager analytics and assignment management

Revision ID: 2f4721a2381f
Revises: 1dd083dcad5b
Create Date: 2026-10-10 10:50:42.813855

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "2f4721a2381f"
down_revision: str | Sequence[str] | None = "1dd083dcad5b"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_index(
        "ix_simulations_team_history",
        "simulations",
        ["organization_id", "started_at", "id"],
        schema="pein",
    )
    op.create_index(
        "uq_scenario_assignments_active",
        "scenario_assignments",
        ["organization_id", "participant_membership_id", "scenario_version_id"],
        unique=True,
        schema="pein",
        postgresql_where=sa.text("cancelled_at IS NULL"),
    )
    manager = _manager()
    tenant = "nullif(current_setting('app.organization_id', true), '')::uuid"
    analytics = "current_setting('app.can_read_team_analytics', true) = 'true'"
    report = "current_setting('app.can_read_team_reports', true) = 'true'"
    target = "nullif(current_setting('app.team_report_participant_id', true), '')::uuid"
    own_sdr = _sdr("simulations.participant_membership_id", "simulations.organization_id")
    root = (
        f"organization_id = {tenant} AND {manager} AND {own_sdr} AND ({analytics} OR "
        f"({report} AND participant_membership_id = {target} AND status = 'ENDED' "
        "AND coach_intervention_id IS NULL))"
    )
    op.execute(
        f"CREATE POLICY simulations_team_read ON pein.simulations "
        f"FOR SELECT TO pein_runtime USING ({root})"
    )
    op.execute(
        f"CREATE POLICY evaluation_team_read ON pein.evaluation_jobs "
        f"FOR SELECT TO pein_runtime USING (organization_id = {tenant} AND {manager} "
        f"AND ({analytics} OR {report}) AND EXISTS (SELECT 1 FROM pein.simulations s "
        "WHERE s.organization_id = evaluation_jobs.organization_id "
        "AND s.id = evaluation_jobs.simulation_id))"
    )
    # Existing job INSERT checked parent visibility. Team visibility must never grant job creation.
    op.execute("""ALTER POLICY evaluation_own_insert ON pein.evaluation_jobs WITH CHECK (
        current_setting('app.can_read_own_simulations', true) = 'true'
        AND EXISTS (SELECT 1 FROM pein.simulations s
          WHERE s.organization_id = evaluation_jobs.organization_id
          AND s.id = evaluation_jobs.simulation_id
          AND s.participant_membership_id =
            nullif(current_setting('app.membership_id', true), '')::uuid))""")
    for table in _report_tables():
        op.execute(
            f"CREATE POLICY {table}_team_report_read ON pein.{table} "
            f"FOR SELECT TO pein_runtime USING (organization_id = {tenant} "
            f"AND {manager} AND {report} AND EXISTS (SELECT 1 FROM pein.simulations s "
            f"WHERE s.organization_id = {table}.organization_id AND s.id = {table}.simulation_id "
            f"AND s.participant_membership_id = {target} AND s.status = 'ENDED' "
            "AND s.coach_intervention_id IS NULL))"
        )
    eligible = _sdr(
        "scenario_assignments.participant_membership_id", "scenario_assignments.organization_id"
    )
    scope = f"organization_id = {tenant} AND {manager} AND {eligible}"
    manage = "current_setting('app.can_manage_assignments', true) = 'true'"
    op.execute(
        f"CREATE POLICY assignments_team_read ON pein.scenario_assignments "
        f"FOR SELECT TO pein_runtime USING ({scope} AND ({analytics} OR {manage}))"
    )
    op.execute("GRANT INSERT ON pein.scenario_assignments TO pein_runtime")
    op.execute("GRANT UPDATE (cancelled_at) ON pein.scenario_assignments TO pein_runtime")
    actor = "nullif(current_setting('app.membership_id', true), '')::uuid"
    op.execute(
        f"CREATE POLICY assignments_manager_insert ON pein.scenario_assignments "
        f"FOR INSERT TO pein_runtime WITH CHECK ({scope} AND {manage} "
        f"AND assigned_by = {actor} AND cancelled_at IS NULL)"
    )
    op.execute(
        f"CREATE POLICY assignments_manager_cancel ON pein.scenario_assignments "
        f"FOR UPDATE TO pein_runtime USING ({scope} AND {manage} AND cancelled_at IS NULL) "
        f"WITH CHECK ({scope} AND {manage} AND cancelled_at IS NOT NULL)"
    )


def downgrade() -> None:
    """Downgrade schema."""
    for policy in (
        "assignments_team_read",
        "assignments_manager_insert",
        "assignments_manager_cancel",
    ):
        op.execute(f"DROP POLICY {policy} ON pein.scenario_assignments")
    op.execute(
        "REVOKE INSERT, UPDATE (cancelled_at) ON pein.scenario_assignments FROM pein_runtime"
    )
    for table in _report_tables():
        op.execute(f"DROP POLICY {table}_team_report_read ON pein.{table}")
    op.execute("DROP POLICY evaluation_team_read ON pein.evaluation_jobs")
    op.execute("DROP POLICY simulations_team_read ON pein.simulations")
    op.execute("""ALTER POLICY evaluation_own_insert ON pein.evaluation_jobs WITH CHECK (
        EXISTS (SELECT 1 FROM pein.simulations s
        WHERE s.organization_id = evaluation_jobs.organization_id
        AND s.id = evaluation_jobs.simulation_id))""")
    op.drop_index(
        "uq_scenario_assignments_active", table_name="scenario_assignments", schema="pein"
    )
    op.drop_index("ix_simulations_team_history", table_name="simulations", schema="pein")


def _manager() -> str:
    return """EXISTS (SELECT 1 FROM pein.organization_memberships manager
        JOIN pein.membership_roles role ON role.organization_id = manager.organization_id
        AND role.membership_id = manager.id
        WHERE manager.organization_id =
          nullif(current_setting('app.organization_id', true), '')::uuid
        AND manager.user_id = nullif(current_setting('app.user_id', true), '')::uuid
        AND manager.active AND role.role_code IN ('OrganizationAdmin', 'SalesManager'))"""


def _sdr(member: str, organization: str) -> str:
    return f"""EXISTS (SELECT 1 FROM pein.organization_memberships participant
        JOIN pein.membership_roles role ON role.organization_id = participant.organization_id
        AND role.membership_id = participant.id
        WHERE participant.organization_id = {organization} AND participant.id = {member}
        AND participant.active AND role.role_code = 'SDR')"""


def _report_tables() -> tuple[str, ...]:
    return (
        "simulation_branches",
        "simulation_commands",
        "simulation_turns",
        "simulation_events",
        "simulation_state_snapshots",
        "discovered_facts",
        "coach_interventions",
        "coaching_commands",
    )
