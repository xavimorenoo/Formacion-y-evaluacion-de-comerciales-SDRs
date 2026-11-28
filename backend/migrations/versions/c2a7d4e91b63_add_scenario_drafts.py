"""Add mutable scenario drafts for the builder.

Revision ID: c2a7d4e91b63
Revises: 9b67e2ac41f0
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "c2a7d4e91b63"
down_revision: str | Sequence[str] | None = "9b67e2ac41f0"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "scenario_drafts",
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("scenario_id", sa.Uuid(), nullable=False),
        sa.Column("public_brief", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("persona_source_id", sa.Uuid(), nullable=True),
        sa.Column("persona_snapshot", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("difficulty", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("facts", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("dependencies", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("objections", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("updated_by", sa.Uuid(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "jsonb_typeof(dependencies) = 'array'",
            name=op.f("ck_scenario_drafts_dependencies_array"),
        ),
        sa.CheckConstraint(
            "jsonb_typeof(difficulty) = 'object'",
            name=op.f("ck_scenario_drafts_difficulty_object"),
        ),
        sa.CheckConstraint(
            "jsonb_typeof(facts) = 'array'", name=op.f("ck_scenario_drafts_facts_array")
        ),
        sa.CheckConstraint(
            "jsonb_typeof(objections) = 'array'",
            name=op.f("ck_scenario_drafts_objections_array"),
        ),
        sa.CheckConstraint(
            "jsonb_typeof(persona_snapshot) = 'object'",
            name=op.f("ck_scenario_drafts_persona_snapshot_object"),
        ),
        sa.CheckConstraint(
            "jsonb_typeof(public_brief) = 'object'",
            name=op.f("ck_scenario_drafts_public_brief_object"),
        ),
        sa.CheckConstraint("revision > 0", name=op.f("ck_scenario_drafts_revision_positive")),
        sa.ForeignKeyConstraint(
            ["organization_id", "persona_source_id"],
            ["pein.prospect_personas.organization_id", "pein.prospect_personas.id"],
            name=op.f("fk_scenario_drafts_organization_id_prospect_personas"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "scenario_id"],
            ["pein.scenarios.organization_id", "pein.scenarios.id"],
            name=op.f("fk_scenario_drafts_organization_id_scenarios"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["updated_by"],
            ["pein.users.id"],
            name=op.f("fk_scenario_drafts_updated_by_users"),
        ),
        sa.PrimaryKeyConstraint("organization_id", "scenario_id", name=op.f("pk_scenario_drafts")),
        schema="pein",
    )
    op.create_index(
        "ix_scenario_drafts_persona_source",
        "scenario_drafts",
        ["organization_id", "persona_source_id"],
        schema="pein",
    )
    op.create_index(
        "ix_scenario_drafts_updated_by",
        "scenario_drafts",
        ["updated_by"],
        schema="pein",
    )
    tenant = "nullif(current_setting('app.organization_id', true), '')::uuid"
    actor = "nullif(current_setting('app.user_id', true), '')::uuid"
    manage = "current_setting('app.can_manage_scenarios', true) = 'true'"
    op.execute("ALTER TABLE pein.scenario_drafts ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE pein.scenario_drafts FORCE ROW LEVEL SECURITY")
    op.execute("REVOKE ALL ON pein.scenario_drafts FROM PUBLIC, anon, authenticated, service_role")
    op.execute("GRANT SELECT, INSERT ON pein.scenario_drafts TO pein_runtime")
    op.execute(
        "GRANT UPDATE (public_brief, persona_source_id, persona_snapshot, difficulty, facts, "
        "dependencies, objections, revision, updated_by, updated_at) "
        "ON pein.scenario_drafts TO pein_runtime"
    )
    op.execute(f"""CREATE POLICY scenario_drafts_read ON pein.scenario_drafts
        FOR SELECT TO pein_runtime USING (organization_id = {tenant} AND {manage})""")
    op.execute(f"""CREATE POLICY scenario_drafts_insert ON pein.scenario_drafts
        FOR INSERT TO pein_runtime WITH CHECK (
          organization_id = {tenant} AND updated_by = {actor} AND {manage})""")
    op.execute(f"""CREATE POLICY scenario_drafts_update ON pein.scenario_drafts
        FOR UPDATE TO pein_runtime USING (organization_id = {tenant} AND {manage})
        WITH CHECK (organization_id = {tenant} AND updated_by = {actor} AND {manage})""")


def downgrade() -> None:
    op.drop_table("scenario_drafts", schema="pein")
