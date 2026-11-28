"""add bounded telemetry retention

Revision ID: 978759c72e9a
Revises: ff726b0aa334
Create Date: 2026-10-19 17:19:36.760376

"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "978759c72e9a"
down_revision: str | Sequence[str] | None = "ff726b0aa334"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    predicate = (
        "organization_id=nullif(current_setting('app.organization_id',true),'')::uuid "
        "AND created_at < now() - interval '30 days'"
    )
    # The owner still observes FORCE RLS: maintenance sees only expired tenant metadata.
    op.execute(
        "CREATE POLICY ai_runs_retention_read ON pein.ai_runs FOR SELECT "
        f"TO pein_migrator USING ({predicate})"
    )
    op.execute(
        "CREATE POLICY ai_runs_retention_delete ON pein.ai_runs FOR DELETE "
        f"TO pein_migrator USING ({predicate})"
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.execute("DROP POLICY ai_runs_retention_delete ON pein.ai_runs")
    op.execute("DROP POLICY ai_runs_retention_read ON pein.ai_runs")
