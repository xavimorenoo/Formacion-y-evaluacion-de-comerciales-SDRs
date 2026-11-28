"""initialize private schema

Revision ID: a4fca9b1eb7d
Revises: none
Create Date: 2026-09-10 08:01:57.949350

"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "a4fca9b1eb7d"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create a private namespace without introducing future business tables."""
    op.execute("CREATE SCHEMA pein AUTHORIZATION pein_migrator")
    op.execute("REVOKE ALL ON SCHEMA pein FROM PUBLIC, anon, authenticated, service_role")
    op.execute("GRANT USAGE ON SCHEMA pein TO pein_runtime")
    op.execute("ALTER DEFAULT PRIVILEGES IN SCHEMA pein REVOKE ALL ON TABLES FROM PUBLIC")
    op.execute("ALTER DEFAULT PRIVILEGES IN SCHEMA pein REVOKE ALL ON SEQUENCES FROM PUBLIC")
    op.execute("ALTER DEFAULT PRIVILEGES IN SCHEMA pein REVOKE EXECUTE ON FUNCTIONS FROM PUBLIC")


def downgrade() -> None:
    """Refuse to drop a schema that still contains objects from later revisions."""
    op.execute("DROP SCHEMA pein RESTRICT")
