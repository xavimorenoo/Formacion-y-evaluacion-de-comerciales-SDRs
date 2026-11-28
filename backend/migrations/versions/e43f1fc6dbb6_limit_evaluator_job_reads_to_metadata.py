"""limit evaluator job reads to metadata

Revision ID: e43f1fc6dbb6
Revises: 5018aa44f882
Create Date: 2026-10-08 17:45:55.655432

"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "e43f1fc6dbb6"
down_revision: str | Sequence[str] | None = "5018aa44f882"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.execute("REVOKE SELECT ON pein.evaluation_jobs FROM pein_worker")
    op.execute("""GRANT SELECT (
        id, organization_id, simulation_id, branch_id, scenario_version_id,
        final_revision, rubric_version, status, attempts, available_at, created_at,
        lease_token, lease_until, error_code, completed_at
    ) ON pein.evaluation_jobs TO pein_worker""")


def downgrade() -> None:
    """Downgrade schema."""
    op.execute("GRANT SELECT ON pein.evaluation_jobs TO pein_worker")
