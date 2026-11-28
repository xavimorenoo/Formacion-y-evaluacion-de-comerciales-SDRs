"""Private, immutable generation provenance on editable scenario drafts."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "81c6a440e917"
down_revision = "49cad21d185f"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "scenario_drafts",
        sa.Column("generation", postgresql.JSONB(none_as_null=True), nullable=True),
        schema="pein",
    )
    op.create_check_constraint(
        "generation_object",
        "scenario_drafts",
        "generation IS NULL OR jsonb_typeof(generation) = 'object'",
        schema="pein",
    )
    # Existing INSERT/SELECT and RLS apply; no UPDATE grant for provenance.


def downgrade() -> None:
    op.drop_constraint(
        op.f("ck_scenario_drafts_generation_object"),
        "scenario_drafts",
        type_="check",
        schema="pein",
    )
    op.drop_column("scenario_drafts", "generation", schema="pein")
