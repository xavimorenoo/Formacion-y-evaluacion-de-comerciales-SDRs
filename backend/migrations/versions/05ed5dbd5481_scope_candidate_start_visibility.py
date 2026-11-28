"""Scope candidate start visibility while its slot is being bound.

Revision ID: 05ed5dbd5481
Revises: 09a4b367eeb5
"""

from alembic import op

revision = "05ed5dbd5481"
down_revision = "09a4b367eeb5"
branch_labels = None
depends_on = None


def _bound() -> str:
    return """organization_id=nullif(current_setting('app.organization_id',true),'')::uuid
      AND EXISTS (SELECT 1 FROM pein.candidate_slots slot
      JOIN pein.candidate_assessments a
      ON a.organization_id=slot.organization_id AND a.id=slot.assessment_id
      WHERE slot.organization_id=simulations.organization_id AND slot.simulation_id=simulations.id
      AND EXISTS (SELECT 1 FROM pein.organization_memberships member
        JOIN pein.membership_roles role ON role.organization_id=member.organization_id
        AND role.membership_id=member.id
        WHERE member.organization_id=a.organization_id
        AND member.user_id=nullif(current_setting('app.user_id',true),'')::uuid AND member.active
        AND ((current_setting('app.can_manage_hiring',true)='true'
          AND role.role_code IN ('OrganizationAdmin','SalesManager'))
          OR (member.id=a.participant_membership_id AND role.role_code='Candidate'
            AND NOT EXISTS (SELECT 1 FROM pein.membership_roles extra
              WHERE extra.organization_id=member.organization_id AND extra.membership_id=member.id
              AND extra.role_code<>'Candidate')))))"""


def _starting() -> str:
    return """organization_id=nullif(current_setting('app.organization_id',true),'')::uuid
      AND id=nullif(current_setting('app.hiring_simulation_id',true),'')::uuid
      AND participant_membership_id=nullif(current_setting('app.membership_id',true),'')::uuid
      AND scenario_version_id=nullif(current_setting('app.hiring_version_id',true),'')::uuid
      AND coach_mode='OFF' AND EXISTS (
        SELECT 1 FROM pein.candidate_slots slot JOIN pein.candidate_assessments a
        ON a.organization_id=slot.organization_id AND a.id=slot.assessment_id
        JOIN pein.organization_memberships member ON member.organization_id=a.organization_id
        AND member.id=a.participant_membership_id
        JOIN pein.membership_roles role ON role.organization_id=member.organization_id
        AND role.membership_id=member.id
        WHERE slot.organization_id=simulations.organization_id
        AND slot.id=nullif(current_setting('app.hiring_slot_id',true),'')::uuid
        AND slot.simulation_id IS NULL AND slot.scenario_version_id=simulations.scenario_version_id
        AND member.id=simulations.participant_membership_id AND member.active
        AND member.user_id=nullif(current_setting('app.user_id',true),'')::uuid
        AND role.role_code='Candidate' AND a.accepted_at IS NOT NULL
        AND a.revoked_at IS NULL AND a.expires_at>now()
        AND NOT EXISTS (SELECT 1 FROM pein.membership_roles extra
          WHERE extra.organization_id=member.organization_id AND extra.membership_id=member.id
          AND extra.role_code<>'Candidate'))"""


def upgrade() -> None:
    op.execute(
        f"ALTER POLICY simulations_hiring_read ON pein.simulations "
        f"USING (({_bound()}) OR ({_starting()}))"
    )


def downgrade() -> None:
    op.execute(f"ALTER POLICY simulations_hiring_read ON pein.simulations USING ({_bound()})")
