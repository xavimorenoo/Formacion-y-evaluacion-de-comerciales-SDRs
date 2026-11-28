from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import and_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.analytics.domain.team import AssignmentView
from app.analytics.infrastructure.tables import scenario_assignments as assignments
from app.analytics.infrastructure.team_repository import (
    SqlTeamAnalytics,
    assignment_query,
    assignment_view,
    eligible_members,
)
from app.organizations.domain.models import OrganizationContext
from app.organizations.domain.roles import Permission
from app.organizations.infrastructure.tables import memberships
from app.scenarios.infrastructure.tables import scenario_versions as versions
from app.scenarios.infrastructure.tables import scenarios
from app.shared.errors import AccessDenied, ResourceNotFound
from app.shared.persistence.context import set_context


class SqlAssignments:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._actor_membership: UUID | None = None

    async def set_context(self, context: OrganizationContext) -> None:
        if Permission.ASSIGNMENTS_MANAGE not in context.permissions:
            raise AccessDenied("No puedes gestionar asignaciones.")
        await SqlTeamAnalytics(self._session).set_context(context)
        await set_context(self._session, can_manage_assignments="true")
        self._actor_membership = await self._session.scalar(
            select(memberships.c.id).where(
                memberships.c.organization_id == context.organization_id,
                memberships.c.user_id == context.user_id,
                memberships.c.active,
            )
        )

    async def _get(self, organization: UUID, assignment: UUID) -> AssignmentView:
        query = assignment_query(
            organization,
            assignments.c.participant_membership_id.in_(
                eligible_members(organization).with_only_columns(memberships.c.id)
            ),
        ).where(assignments.c.id == assignment)
        row = (await self._session.execute(query)).mappings().one_or_none()
        if row is None:
            raise ResourceNotFound("La asignación no está disponible.")
        return assignment_view(row)

    async def create(
        self,
        organization: UUID,
        participant: UUID,
        version: UUID,
        actor: UUID,
        now: datetime,
        due: datetime | None,
    ) -> tuple[AssignmentView, bool]:
        available = await self._session.scalar(
            select(versions.c.id)
            .join(
                scenarios,
                and_(
                    scenarios.c.organization_id == versions.c.organization_id,
                    scenarios.c.id == versions.c.scenario_id,
                ),
            )
            .where(
                versions.c.organization_id == organization,
                versions.c.id == version,
                versions.c.sealed,
                scenarios.c.archived_at.is_(None),
            )
            .with_for_update(of=scenarios)
        )
        if available is None:
            raise ResourceNotFound("Selecciona una versión publicada y activa de esta empresa.")
        inserted = await self._session.scalar(
            insert(assignments)
            .values(
                id=uuid4(),
                organization_id=organization,
                participant_membership_id=participant,
                scenario_version_id=version,
                assigned_by=self._actor_membership,
                assigned_at=now,
                due_at=due,
            )
            .on_conflict_do_nothing(
                index_elements=[
                    assignments.c.organization_id,
                    assignments.c.participant_membership_id,
                    assignments.c.scenario_version_id,
                ],
                index_where=assignments.c.cancelled_at.is_(None),
            )
            .returning(assignments.c.id)
        )
        assignment = inserted or await self._session.scalar(
            select(assignments.c.id).where(
                assignments.c.organization_id == organization,
                assignments.c.participant_membership_id == participant,
                assignments.c.scenario_version_id == version,
                assignments.c.cancelled_at.is_(None),
            )
        )
        if assignment is None:
            raise ResourceNotFound("La asignación no está disponible.")
        return await self._get(organization, assignment), inserted is not None

    async def cancel(
        self, organization: UUID, assignment: UUID, now: datetime
    ) -> tuple[AssignmentView, bool]:
        previous = await self._get(organization, assignment)
        if previous.cancelled_at is not None:
            return previous, False
        changed = await self._session.scalar(
            update(assignments)
            .where(
                assignments.c.organization_id == organization,
                assignments.c.id == assignment,
                assignments.c.cancelled_at.is_(None),
            )
            .values(cancelled_at=now)
            .returning(assignments.c.id)
        )
        return await self._get(organization, assignment), changed is not None
