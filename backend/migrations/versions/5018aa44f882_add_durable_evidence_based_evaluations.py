"""add durable evidence based evaluations

Revision ID: 5018aa44f882
Revises: bf23dbbd27af
Create Date: 2026-10-08 17:38:46.359827

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "5018aa44f882"
down_revision: str | Sequence[str] | None = "bf23dbbd27af"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "evaluation_jobs",
        sa.Column("id", sa.Uuid(), primary_key=True),
        *(
            sa.Column(name, sa.Uuid(), nullable=False)
            for name in ("organization_id", "simulation_id", "branch_id", "scenario_version_id")
        ),
        sa.Column("final_revision", sa.Integer(), nullable=False),
        sa.Column("rubric_version", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(15), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("available_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("lease_token", sa.Uuid()),
        sa.Column("lease_until", sa.DateTime(timezone=True)),
        sa.Column("error_code", sa.String(80)),
        sa.Column("result", postgresql.JSONB(none_as_null=True)),
        sa.Column("completed_at", sa.DateTime(timezone=True)),
        sa.UniqueConstraint(
            "organization_id", "simulation_id", "branch_id", "final_revision", "rubric_version"
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "simulation_id", "branch_id"],
            [
                "pein.simulation_branches.organization_id",
                "pein.simulation_branches.simulation_id",
                "pein.simulation_branches.id",
            ],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "scenario_version_id"],
            ["pein.scenario_versions.organization_id", "pein.scenario_versions.id"],
        ),
        sa.CheckConstraint(
            "final_revision > 0 AND rubric_version = 1 AND attempts BETWEEN 0 AND 3",
            name="evaluation_versions",
        ),
        sa.CheckConstraint(
            "status IN ('PENDING', 'RUNNING', 'COMPLETED', 'FAILED')", name="evaluation_status"
        ),
        sa.CheckConstraint(
            "(status = 'RUNNING' AND lease_token IS NOT NULL AND lease_until IS NOT NULL) OR "
            "(status <> 'RUNNING' AND lease_token IS NULL AND lease_until IS NULL)",
            name="evaluation_lease",
        ),
        sa.CheckConstraint(
            "(status = 'COMPLETED' AND result IS NOT NULL AND completed_at IS NOT NULL) OR "
            "(status <> 'COMPLETED' AND result IS NULL AND completed_at IS NULL)",
            name="evaluation_result",
        ),
        schema="pein",
    )
    op.create_index(
        "ix_evaluation_jobs_dispatch",
        "evaluation_jobs",
        ["status", "available_at", "lease_until"],
        schema="pein",
    )
    _security()
    op.execute("""
        CREATE FUNCTION pein.guard_evaluation_job() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
          IF TG_OP = 'INSERT' THEN
            IF NEW.status <> 'PENDING' OR NEW.attempts <> 0 OR NOT EXISTS (
              SELECT 1 FROM pein.simulations s WHERE s.organization_id = NEW.organization_id
              AND s.id = NEW.simulation_id AND s.active_branch_id = NEW.branch_id
              AND s.scenario_version_id = NEW.scenario_version_id
              AND s.revision = NEW.final_revision
              AND s.status = 'ENDED' AND s.coach_intervention_id IS NULL
            ) THEN
              RAISE EXCEPTION 'Evaluation requires a final call' USING ERRCODE = '23514';
            END IF;
          ELSIF OLD.status IN ('COMPLETED', 'FAILED') OR
            ROW(NEW.id, NEW.organization_id, NEW.simulation_id, NEW.branch_id,
                NEW.scenario_version_id, NEW.final_revision, NEW.rubric_version, NEW.created_at)
            IS DISTINCT FROM ROW(OLD.id, OLD.organization_id, OLD.simulation_id, OLD.branch_id,
                OLD.scenario_version_id, OLD.final_revision, OLD.rubric_version, OLD.created_at)
          THEN RAISE EXCEPTION 'Immutable evaluation target/result' USING ERRCODE = '23514';
          END IF;
          RETURN NEW;
        END $$;
        CREATE TRIGGER evaluation_target_guard BEFORE INSERT OR UPDATE ON pein.evaluation_jobs
          FOR EACH ROW EXECUTE FUNCTION pein.guard_evaluation_job();
    """)


SIM_TABLES = (
    "simulations",
    "simulation_branches",
    "simulation_turns",
    "simulation_events",
    "simulation_state_snapshots",
    "discovered_facts",
    "coach_interventions",
    "simulation_turn_leases",
)
SCENARIO_TABLES = (
    "scenario_versions",
    "scenario_facts",
    "scenario_fact_dependencies",
    "scenario_objections",
)


def _security() -> None:
    op.execute("ALTER TABLE pein.evaluation_jobs ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE pein.evaluation_jobs FORCE ROW LEVEL SECURITY")
    op.execute("REVOKE ALL ON pein.evaluation_jobs FROM PUBLIC, anon, authenticated, service_role")
    op.execute("GRANT USAGE ON SCHEMA pein TO pein_worker")
    op.execute("GRANT SELECT, INSERT ON pein.evaluation_jobs TO pein_runtime")
    op.execute("GRANT SELECT ON pein.evaluation_jobs TO pein_worker")
    op.execute(
        "GRANT UPDATE (status, attempts, available_at, lease_token, lease_until, "
        "error_code, result, completed_at) ON pein.evaluation_jobs TO pein_worker"
    )
    own = (
        "EXISTS (SELECT 1 FROM pein.simulations s "
        "WHERE s.organization_id = evaluation_jobs.organization_id "
        "AND s.id = evaluation_jobs.simulation_id)"
    )
    op.execute(
        "CREATE POLICY evaluation_own_read ON pein.evaluation_jobs "
        f"FOR SELECT TO pein_runtime USING ({own})"
    )
    op.execute(
        "CREATE POLICY evaluation_own_insert ON pein.evaluation_jobs "
        f"FOR INSERT TO pein_runtime WITH CHECK ({own})"
    )
    # Business data needs a live lease.
    op.execute(
        "CREATE POLICY evaluation_worker_read ON pein.evaluation_jobs "
        "FOR SELECT TO pein_worker USING (true)"
    )
    op.execute(
        "CREATE POLICY evaluation_worker_update ON pein.evaluation_jobs "
        "FOR UPDATE TO pein_worker USING (status IN ('PENDING', 'RUNNING')) WITH CHECK (true)"
    )
    lease = (
        "j.id = nullif(current_setting('app.evaluation_job_id', true), '')::uuid "
        "AND j.lease_token = nullif(current_setting('app.evaluation_lease_token', true), '')::uuid "
        "AND j.status = 'RUNNING' AND j.lease_until > now()"
    )
    for table in SIM_TABLES:
        sim_column = "id" if table == "simulations" else "simulation_id"
        predicate = (
            f"EXISTS (SELECT 1 FROM pein.evaluation_jobs j WHERE {lease} "
            f"AND j.organization_id = {table}.organization_id "
            f"AND j.simulation_id = {table}.{sim_column})"
        )
        op.execute(f"GRANT SELECT ON pein.{table} TO pein_worker")
        op.execute(
            f"CREATE POLICY evaluation_worker_source ON pein.{table} "
            f"FOR SELECT TO pein_worker USING ({predicate})"
        )
    for table in SCENARIO_TABLES:
        version_column = "id" if table == "scenario_versions" else "scenario_version_id"
        predicate = (
            f"EXISTS (SELECT 1 FROM pein.evaluation_jobs j WHERE {lease} "
            f"AND j.organization_id = {table}.organization_id "
            f"AND j.scenario_version_id = {table}.{version_column})"
        )
        op.execute(f"GRANT SELECT ON pein.{table} TO pein_worker")
        op.execute(
            f"CREATE POLICY evaluation_worker_source ON pein.{table} "
            f"FOR SELECT TO pein_worker USING ({predicate})"
        )


def downgrade() -> None:
    """Downgrade schema."""
    for table in (*SIM_TABLES, *SCENARIO_TABLES):
        op.execute(f"DROP POLICY evaluation_worker_source ON pein.{table}")
        op.execute(f"REVOKE SELECT ON pein.{table} FROM pein_worker")
    op.drop_table("evaluation_jobs", schema="pein")
    op.execute("DROP FUNCTION pein.guard_evaluation_job()")
