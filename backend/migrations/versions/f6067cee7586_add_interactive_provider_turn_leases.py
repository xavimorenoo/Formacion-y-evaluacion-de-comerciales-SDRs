"""add interactive provider turn leases

Revision ID: f6067cee7586
Revises: d7e6f8a3c412
Create Date: 2026-10-03 00:28:23.738114

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "f6067cee7586"
down_revision: str | Sequence[str] | None = "d7e6f8a3c412"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

BRANCH_GUARD_SQL = """
    CREATE OR REPLACE FUNCTION pein.require_simulation_active_branch()
    RETURNS trigger LANGUAGE plpgsql SET search_path = pein, pg_temp AS $$
    DECLARE current_row pein.simulations%ROWTYPE; expected_status text;
    BEGIN
      SELECT * INTO current_row FROM pein.simulations WHERE id = NEW.id;
      IF NOT FOUND THEN RETURN NEW; END IF;
      expected_status := CASE WHEN current_row.status = 'ENDED' THEN 'CLOSED' ELSE 'ACTIVE' END;
      IF current_row.active_branch_id IS NULL OR NOT EXISTS (
        SELECT 1 FROM pein.simulation_branches branch
        WHERE branch.organization_id = current_row.organization_id
          AND branch.simulation_id = current_row.id
          AND branch.id = current_row.active_branch_id
          AND branch.status = expected_status
      ) THEN
        RAISE EXCEPTION 'simulation active branch is inconsistent' USING ERRCODE = '23514';
      END IF;
      RETURN NEW;
    END;
    $$
"""


def upgrade() -> None:
    """Upgrade schema."""
    # A deferred trigger must inspect the final row, including multiple updates in one transaction.
    op.execute(BRANCH_GUARD_SQL)
    op.add_column(
        "simulations",
        sa.Column("excluded_seconds", sa.Float(), server_default="0", nullable=False),
        schema="pein",
    )
    op.create_check_constraint(
        op.f("ck_simulations_excluded_seconds_nonnegative"),
        "simulations",
        "excluded_seconds >= 0",
        schema="pein",
    )
    op.create_table(
        "simulation_turn_leases",
        sa.Column("simulation_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("command_id", sa.Uuid(), nullable=False),
        sa.Column("input_hash", sa.String(64), nullable=False),
        sa.Column("expected_revision", sa.Integer(), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("simulation_id", name=op.f("pk_simulation_turn_leases")),
        sa.UniqueConstraint("id", name=op.f("uq_simulation_turn_leases_id")),
        sa.ForeignKeyConstraint(
            ["organization_id", "simulation_id"],
            ["pein.simulations.organization_id", "pein.simulations.id"],
            ondelete="CASCADE",
            name=op.f("fk_simulation_turn_leases_organization_id_simulations"),
        ),
        sa.CheckConstraint(
            "expires_at > started_at", name=op.f("ck_simulation_turn_leases_positive_duration")
        ),
        sa.CheckConstraint(
            "expected_revision > 0", name=op.f("ck_simulation_turn_leases_revision_positive")
        ),
        sa.CheckConstraint(
            "input_hash ~ '^[0-9a-f]{64}$'",
            name=op.f("ck_simulation_turn_leases_input_hash_sha256"),
        ),
        schema="pein",
    )
    op.execute("GRANT UPDATE (excluded_seconds) ON pein.simulations TO pein_runtime")
    op.execute("ALTER TABLE pein.simulation_turn_leases ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE pein.simulation_turn_leases FORCE ROW LEVEL SECURITY")
    op.execute(
        "REVOKE ALL ON pein.simulation_turn_leases FROM PUBLIC, anon, authenticated, service_role"
    )
    op.execute("GRANT SELECT, INSERT, DELETE ON pein.simulation_turn_leases TO pein_runtime")
    own = """
        organization_id = nullif(current_setting('app.organization_id', true), '')::uuid
        AND EXISTS (
            SELECT 1 FROM pein.simulations parent
            WHERE parent.organization_id = simulation_turn_leases.organization_id
            AND parent.id = simulation_turn_leases.simulation_id
            AND parent.participant_membership_id =
                nullif(current_setting('app.membership_id', true), '')::uuid
        )
    """
    practice = "current_setting('app.can_practice_simulations', true) = 'true'"
    read = "current_setting('app.can_read_own_simulations', true) = 'true'"
    op.execute(f"""CREATE POLICY turn_leases_read ON pein.simulation_turn_leases
        FOR SELECT TO pein_runtime USING ({own} AND ({practice} OR {read}))""")
    op.execute(f"""CREATE POLICY turn_leases_insert ON pein.simulation_turn_leases
        FOR INSERT TO pein_runtime WITH CHECK ({own} AND {practice})""")
    op.execute(f"""CREATE POLICY turn_leases_delete ON pein.simulation_turn_leases
        FOR DELETE TO pein_runtime USING ({own} AND {practice})""")


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("simulation_turn_leases", schema="pein")
    op.drop_constraint(
        op.f("ck_simulations_excluded_seconds_nonnegative"),
        "simulations",
        schema="pein",
        type_="check",
    )
    op.drop_column("simulations", "excluded_seconds", schema="pein")
    op.execute(
        BRANCH_GUARD_SQL.replace(
            "SELECT * INTO current_row FROM pein.simulations WHERE id = NEW.id;",
            "current_row := NEW;",
        ).replace("IF NOT FOUND THEN RETURN NEW; END IF;", "")
    )
