"""Enforce candidate result sharing at the evaluation SELECT policy."""

from alembic import op

revision = "17ef5601ab82"
down_revision = "05ed5dbd5481"
branch_labels = None
depends_on = None


def _condition(*, restrict: bool) -> str:
    manager = """current_setting('app.can_manage_hiring',true)='true' AND EXISTS (
      SELECT 1 FROM pein.organization_memberships m JOIN pein.membership_roles r
      ON r.organization_id=m.organization_id AND r.membership_id=m.id
      WHERE m.organization_id=evaluation_jobs.organization_id AND m.active
      AND m.user_id=nullif(current_setting('app.user_id',true),'')::uuid
      AND r.role_code IN ('OrganizationAdmin','SalesManager'))"""
    sharing = """AND current_setting('app.hiring_report',true)='true'
      AND a.results_policy='AFTER_COMPLETION' AND NOT EXISTS (
      SELECT 1 FROM pein.candidate_slots pending LEFT JOIN pein.simulations s
      ON s.organization_id=pending.organization_id AND s.id=pending.simulation_id
      WHERE pending.organization_id=a.organization_id AND pending.assessment_id=a.id
      AND (pending.simulation_id IS NULL OR s.status IS DISTINCT FROM 'ENDED'))"""
    candidate = f"""evaluation_jobs.simulation_id=
      nullif(current_setting('app.hiring_simulation_id',true),'')::uuid AND EXISTS (
      SELECT 1 FROM pein.candidate_slots slot JOIN pein.candidate_assessments a
      ON a.organization_id=slot.organization_id AND a.id=slot.assessment_id
      JOIN pein.organization_memberships m ON m.organization_id=a.organization_id
      AND m.id=a.participant_membership_id JOIN pein.membership_roles r
      ON r.organization_id=m.organization_id AND r.membership_id=m.id
      WHERE slot.organization_id=evaluation_jobs.organization_id
      AND slot.simulation_id=evaluation_jobs.simulation_id
      AND slot.id=nullif(current_setting('app.hiring_slot_id',true),'')::uuid
      AND slot.scenario_version_id=
        nullif(current_setting('app.hiring_version_id',true),'')::uuid
      AND m.user_id=nullif(current_setting('app.user_id',true),'')::uuid
      AND m.active AND r.role_code='Candidate' AND NOT EXISTS (
      SELECT 1 FROM pein.membership_roles extra WHERE extra.organization_id=m.organization_id
      AND extra.membership_id=m.id AND extra.role_code<>'Candidate')
      AND a.revoked_at IS NULL AND a.expires_at>now() {sharing if restrict else ""})"""
    return f"""evaluation_jobs.organization_id=
      nullif(current_setting('app.organization_id',true),'')::uuid AND EXISTS (
      SELECT 1 FROM pein.simulations s WHERE s.organization_id=evaluation_jobs.organization_id
      AND s.id=evaluation_jobs.simulation_id AND s.status='ENDED') AND EXISTS (
      SELECT 1 FROM pein.candidate_slots slot
      WHERE slot.organization_id=evaluation_jobs.organization_id
      AND slot.simulation_id=evaluation_jobs.simulation_id)
      AND (({manager}) OR ({candidate}))"""


def upgrade() -> None:
    op.execute(
        "ALTER POLICY evaluation_jobs_hiring_read ON pein.evaluation_jobs USING "
        f"({_condition(restrict=True)})"
    )


def downgrade() -> None:
    op.execute(
        "ALTER POLICY evaluation_jobs_hiring_read ON pein.evaluation_jobs USING "
        f"({_condition(restrict=False)})"
    )
