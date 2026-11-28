"""Pin trigger guards to trusted schemas without changing their access rules.

Revision ID: c7e8b4d2a190
Revises: 978759c72e9a
Create Date: 2026-10-31
"""

from collections.abc import Sequence

from alembic import op

revision: str = "c7e8b4d2a190"
down_revision: str | Sequence[str] | None = "978759c72e9a"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

GUARDS = (
    "guard_evaluation_job",
    "guard_candidate_claim_role",
    "guard_candidate_assessment",
    "guard_candidate_slot",
    "require_candidate_battery",
)


def upgrade() -> None:
    # Business relations are already schema-qualified in every function body.
    # Explicit pg_temp last prevents implicit temporary-schema precedence.
    for name in GUARDS:
        op.execute(f"ALTER FUNCTION pein.{name}() SET search_path = pg_catalog, pg_temp")


def downgrade() -> None:
    for name in GUARDS:
        op.execute(f"ALTER FUNCTION pein.{name}() RESET search_path")
