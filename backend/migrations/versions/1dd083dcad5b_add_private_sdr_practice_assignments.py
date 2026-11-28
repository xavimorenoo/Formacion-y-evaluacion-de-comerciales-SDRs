"""add private SDR practice assignments

Revision ID: 1dd083dcad5b
Revises: e43f1fc6dbb6
Create Date: 2026-10-09 18:16:50.310382

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "1dd083dcad5b"
down_revision: str | Sequence[str] | None = "e43f1fc6dbb6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "scenario_assignments",
        sa.Column("id", sa.Uuid(), primary_key=True),
        *(
            sa.Column(name, sa.Uuid(), nullable=False)
            for name in (
                "organization_id",
                "participant_membership_id",
                "scenario_version_id",
                "assigned_by",
            )
        ),
        sa.Column("assigned_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("due_at", sa.DateTime(timezone=True)),
        sa.Column("cancelled_at", sa.DateTime(timezone=True)),
        sa.ForeignKeyConstraint(
            ["organization_id", "scenario_version_id"],
            ["pein.scenario_versions.organization_id", "pein.scenario_versions.id"],
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "participant_membership_id"],
            ["pein.organization_memberships.organization_id", "pein.organization_memberships.id"],
            ondelete="CASCADE",
            name="fk_scenario_assignments_participant",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "assigned_by"],
            ["pein.organization_memberships.organization_id", "pein.organization_memberships.id"],
            name="fk_scenario_assignments_assigner",
        ),
        schema="pein",
    )
    op.create_index(
        "ix_scenario_assignments_participant",
        "scenario_assignments",
        ["organization_id", "participant_membership_id"],
        schema="pein",
    )
    op.create_index(
        "ix_simulations_own_history",
        "simulations",
        ["organization_id", "participant_membership_id", "started_at", "id"],
        schema="pein",
    )
    op.execute("ALTER TABLE pein.scenario_assignments ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE pein.scenario_assignments FORCE ROW LEVEL SECURITY")
    op.execute(
        "REVOKE ALL ON pein.scenario_assignments FROM PUBLIC, anon, authenticated, service_role"
    )
    op.execute("GRANT SELECT ON pein.scenario_assignments TO pein_runtime")
    op.execute("""CREATE POLICY assignments_read_own ON pein.scenario_assignments
        FOR SELECT TO pein_runtime USING (
          organization_id = nullif(current_setting('app.organization_id', true), '')::uuid
          AND participant_membership_id =
              nullif(current_setting('app.membership_id', true), '')::uuid
          AND current_setting('app.can_read_own_simulations', true) = 'true'
        )""")
    op.execute("""CREATE FUNCTION pein.require_assignment_sealed_version() RETURNS trigger
        LANGUAGE plpgsql SET search_path = pein, pg_temp AS $$
        BEGIN
          IF NOT EXISTS (SELECT 1 FROM pein.scenario_versions v
            WHERE v.organization_id = NEW.organization_id
            AND v.id = NEW.scenario_version_id AND v.sealed) THEN
            RAISE EXCEPTION 'Assignment requires sealed version' USING ERRCODE = '23514';
          END IF;
          RETURN NEW;
        END $$;
        CREATE TRIGGER assignment_sealed_version BEFORE INSERT OR UPDATE
          ON pein.scenario_assignments FOR EACH ROW
          EXECUTE FUNCTION pein.require_assignment_sealed_version();
    """)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("scenario_assignments", schema="pein")
    op.execute("DROP FUNCTION pein.require_assignment_sealed_version()")
    op.drop_index("ix_simulations_own_history", table_name="simulations", schema="pein")
