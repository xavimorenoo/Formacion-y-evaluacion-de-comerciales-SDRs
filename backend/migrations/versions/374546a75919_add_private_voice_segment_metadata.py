"""add_private_voice_segment_metadata

Revision ID: 374546a75919
Revises: 81c6a440e917
Create Date: 2026-10-12 15:31:44.974634

"""

import sqlalchemy as sa
from alembic import op

revision = "374546a75919"
down_revision = "81c6a440e917"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "simulation_voice_segments",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("simulation_id", sa.Uuid(), nullable=False),
        sa.Column("branch_id", sa.Uuid(), nullable=False),
        sa.Column("speaker", sa.String(20), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("provider", sa.String(30), nullable=False),
        sa.Column("model", sa.String(200), nullable=False),
        sa.Column("mime_type", sa.String(40), nullable=False),
        sa.Column("byte_count", sa.Integer(), nullable=False),
        sa.Column("duration_ms", sa.Integer(), nullable=False),
        sa.Column("provider_duration_ms", sa.Integer()),
        sa.Column("confidence", sa.Float()),
        sa.Column("latency_ms", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("base_revision", sa.Integer(), nullable=False),
        sa.Column("command_id", sa.Uuid()),
        sa.Column("turn_id", sa.Uuid()),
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
            ["organization_id", "simulation_id", "branch_id", "turn_id"],
            [
                "pein.simulation_turns.organization_id",
                "pein.simulation_turns.simulation_id",
                "pein.simulation_turns.branch_id",
                "pein.simulation_turns.id",
            ],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "simulation_id", "command_id"],
            [
                "pein.simulation_commands.organization_id",
                "pein.simulation_commands.simulation_id",
                "pein.simulation_commands.id",
            ],
            ondelete="CASCADE",
        ),
        sa.CheckConstraint("speaker IN ('SDR', 'PROSPECT')", name="speaker"),
        sa.CheckConstraint("char_length(text) BETWEEN 1 AND 4000", name="text_length"),
        sa.CheckConstraint(
            "duration_ms BETWEEN 1 AND 180000 AND byte_count BETWEEN 16 AND 10485760",
            name="audio_bounds",
        ),
        sa.CheckConstraint(
            "confidence IS NULL OR (confidence >= 0 AND confidence <= 1)", name="confidence"
        ),
        sa.CheckConstraint(
            "provider_duration_ms IS NULL OR provider_duration_ms BETWEEN 1 AND 180000",
            name="provider_duration",
        ),
        sa.CheckConstraint("latency_ms >= 0 AND base_revision > 0", name="timing"),
        sa.CheckConstraint(
            "(speaker = 'SDR' AND turn_id IS NULL) OR "
            "(speaker = 'PROSPECT' AND turn_id IS NOT NULL AND command_id IS NULL)",
            name="attachment_shape",
        ),
        schema="pein",
    )
    op.create_index(
        "ix_voice_segments_call",
        "simulation_voice_segments",
        ["organization_id", "simulation_id"],
        schema="pein",
    )
    op.create_index(
        "uq_voice_segments_prospect",
        "simulation_voice_segments",
        ["organization_id", "simulation_id", "turn_id"],
        unique=True,
        postgresql_where=sa.text("speaker = 'PROSPECT'"),
        schema="pein",
    )
    op.create_index(
        "uq_voice_segments_command",
        "simulation_voice_segments",
        ["organization_id", "simulation_id", "command_id"],
        unique=True,
        postgresql_where=sa.text("command_id IS NOT NULL"),
        schema="pein",
    )
    op.execute("ALTER TABLE pein.simulation_voice_segments ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE pein.simulation_voice_segments FORCE ROW LEVEL SECURITY")
    op.execute(
        "REVOKE ALL ON pein.simulation_voice_segments "
        "FROM PUBLIC, anon, authenticated, service_role"
    )
    op.execute("GRANT SELECT, INSERT ON pein.simulation_voice_segments TO pein_runtime")
    op.execute("GRANT UPDATE (command_id) ON pein.simulation_voice_segments TO pein_runtime")
    owner = (
        "organization_id = nullif(current_setting('app.organization_id',true),'')::uuid "
        "AND EXISTS (SELECT 1 FROM pein.simulations parent "
        "WHERE parent.organization_id = simulation_voice_segments.organization_id "
        "AND parent.id = simulation_voice_segments.simulation_id "
        "AND parent.participant_membership_id = "
        "nullif(current_setting('app.membership_id',true),'')::uuid)"
    )
    op.execute(
        "CREATE POLICY voice_owner_read ON pein.simulation_voice_segments "
        f"FOR SELECT TO pein_runtime USING ({owner})"
    )
    op.execute(
        "CREATE POLICY voice_owner_insert ON pein.simulation_voice_segments "
        f"FOR INSERT TO pein_runtime WITH CHECK ({owner})"
    )
    op.execute(
        "CREATE POLICY voice_owner_attach ON pein.simulation_voice_segments "
        f"FOR UPDATE TO pein_runtime USING ({owner}) WITH CHECK ({owner})"
    )
    op.execute("""
        CREATE FUNCTION pein.guard_voice_segment() RETURNS trigger
        LANGUAGE plpgsql SECURITY INVOKER SET search_path = pein, pg_temp AS $$
        BEGIN
          IF TG_OP = 'UPDATE' AND OLD.command_id IS NOT NULL
            AND NEW.command_id IS DISTINCT FROM OLD.command_id THEN
            RAISE EXCEPTION 'voice attachment is immutable' USING ERRCODE='23514';
          END IF;
          IF NEW.command_id IS NOT NULL AND NOT EXISTS (
            SELECT 1 FROM pein.simulation_commands c
            WHERE c.organization_id=NEW.organization_id AND c.simulation_id=NEW.simulation_id
              AND c.id=NEW.command_id AND c.branch_id=NEW.branch_id
              AND c.expected_revision=NEW.base_revision
          ) THEN RAISE EXCEPTION 'voice command must match capture' USING ERRCODE='23514'; END IF;
          IF NEW.speaker='PROSPECT' AND NOT EXISTS (
            SELECT 1 FROM pein.simulation_turns t
            WHERE t.organization_id=NEW.organization_id AND t.simulation_id=NEW.simulation_id
              AND t.branch_id=NEW.branch_id AND t.id=NEW.turn_id
              AND t.speaker='PROSPECT' AND t.text=NEW.text
          ) THEN
            RAISE EXCEPTION 'voice output must match confirmed turn' USING ERRCODE='23514';
          END IF;
          RETURN NEW;
        END $$
    """)
    op.execute(
        "CREATE TRIGGER voice_segment_guard BEFORE INSERT OR UPDATE "
        "ON pein.simulation_voice_segments "
        "FOR EACH ROW EXECUTE FUNCTION pein.guard_voice_segment()"
    )


def downgrade() -> None:
    op.drop_table("simulation_voice_segments", schema="pein")
    op.execute("DROP FUNCTION pein.guard_voice_segment()")
