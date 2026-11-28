"""Ordinary evaluation visibility must not inherit candidate simulation access."""

from alembic import op

revision = "49cad21d185f"
down_revision = "38b6059b2ae1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""ALTER POLICY evaluation_own_read ON pein.evaluation_jobs USING (
      organization_id=nullif(current_setting('app.organization_id',true),'')::uuid
      AND current_setting('app.can_read_own_simulations',true)='true' AND EXISTS (
      SELECT 1 FROM pein.simulations s JOIN pein.organization_memberships m
      ON m.organization_id=s.organization_id AND m.id=s.participant_membership_id
      JOIN pein.membership_roles r ON r.organization_id=m.organization_id AND r.membership_id=m.id
      WHERE s.organization_id=evaluation_jobs.organization_id AND s.id=evaluation_jobs.simulation_id
      AND m.id=nullif(current_setting('app.membership_id',true),'')::uuid
      AND m.user_id=nullif(current_setting('app.user_id',true),'')::uuid AND m.active
      AND r.role_code IN ('OrganizationAdmin','SalesManager','Coach','SDR')))
    """)


def downgrade() -> None:
    op.execute("""ALTER POLICY evaluation_own_read ON pein.evaluation_jobs USING (
      EXISTS (SELECT 1 FROM pein.simulations s
      WHERE s.organization_id=evaluation_jobs.organization_id
      AND s.id=evaluation_jobs.simulation_id))
    """)
