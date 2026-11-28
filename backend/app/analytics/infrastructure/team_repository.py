"""Bounded manager queries. All predicates name the company and current SDR membership."""

from typing import Any
from uuid import UUID

from sqlalchemy import Select, and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.elements import ColumnElement

from app.analytics.application.ports import ParticipantAnalytics
from app.analytics.domain.models import PAGE_SIZE, SAMPLE_LIMIT, AssignedScenario, DashboardFilter
from app.analytics.domain.team import (
    AssignmentVersion,
    AssignmentView,
    MemberSummary,
    TeamAttempt,
    TeamMember,
)
from app.analytics.infrastructure.read_models import attempt_from_row, attempt_query
from app.analytics.infrastructure.repository import SqlParticipantAnalytics
from app.analytics.infrastructure.tables import scenario_assignments as assignments
from app.identity.infrastructure.tables import users
from app.organizations.domain.models import OrganizationContext
from app.organizations.domain.roles import Permission
from app.organizations.infrastructure.tables import membership_roles, memberships
from app.scenarios.infrastructure.repository import SqlScenarios
from app.scenarios.infrastructure.tables import scenario_versions as versions
from app.scenarios.infrastructure.tables import scenarios
from app.shared.errors import AccessDenied
from app.shared.persistence.context import set_context
from app.simulations.infrastructure.repository import SqlSimulations
from app.simulations.infrastructure.tables import simulations


def eligible_members(organization: UUID, search: str = "") -> Select[Any]:
    statement = (
        select(memberships.c.id, users.c.display_name)
        .join(users, users.c.id == memberships.c.user_id)
        .where(
            memberships.c.organization_id == organization,
            memberships.c.active,
            select(membership_roles.c.membership_id)
            .where(
                membership_roles.c.organization_id == organization,
                membership_roles.c.membership_id == memberships.c.id,
                membership_roles.c.role_code == "SDR",
            )
            .exists(),
        )
    )
    statement = statement.correlate(None)
    return (
        statement.where(users.c.display_name.icontains(search, autoescape=True))
        if search
        else statement
    )


def assignment_query(organization: UUID, participant: ColumnElement[bool]) -> Select[Any]:
    completed = (
        select(func.count())
        .where(
            simulations.c.organization_id == assignments.c.organization_id,
            simulations.c.participant_membership_id == assignments.c.participant_membership_id,
            simulations.c.scenario_version_id == assignments.c.scenario_version_id,
            simulations.c.started_at >= assignments.c.assigned_at,
            simulations.c.status == "ENDED",
            simulations.c.coach_intervention_id.is_(None),
        )
        .correlate(assignments)
        .scalar_subquery()
    )
    return (
        select(
            assignments,
            scenarios.c.title,
            scenarios.c.archived_at,
            versions.c.scenario_id,
            versions.c.version_number,
            users.c.display_name,
            completed.label("completed_attempts"),
        )
        .join(
            versions,
            and_(
                versions.c.organization_id == assignments.c.organization_id,
                versions.c.id == assignments.c.scenario_version_id,
            ),
        )
        .join(
            scenarios,
            and_(
                scenarios.c.organization_id == versions.c.organization_id,
                scenarios.c.id == versions.c.scenario_id,
            ),
        )
        .join(
            memberships,
            and_(
                memberships.c.organization_id == assignments.c.organization_id,
                memberships.c.id == assignments.c.participant_membership_id,
            ),
        )
        .join(users, users.c.id == memberships.c.user_id)
        .where(assignments.c.organization_id == organization, participant)
    )


def assignment_view(row: Any) -> AssignmentView:
    return AssignmentView(
        AssignedScenario(
            row["id"],
            row["scenario_id"],
            row["scenario_version_id"],
            row["title"],
            row["version_number"],
            row["assigned_at"],
            row["due_at"],
            row["completed_attempts"],
            row["archived_at"] is None,
        ),
        TeamMember(row["participant_membership_id"], row["display_name"]),
        row["cancelled_at"],
    )


class SqlTeamAnalytics:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._context: OrganizationContext | None = None

    async def set_context(self, context: OrganizationContext) -> None:
        if Permission.ANALYTICS_READ_TEAM not in context.permissions:
            raise AccessDenied("No puedes consultar la analítica de equipo.")
        await SqlSimulations(self._session).set_context(context)
        await SqlScenarios(self._session).set_context(context)
        await set_context(self._session, can_read_team_analytics="true")
        self._context = context

    def _query(self, organization: UUID, filters: DashboardFilter, search: str) -> Select[Any]:
        return attempt_query(
            organization,
            filters,
            simulations.c.participant_membership_id.in_(
                eligible_members(organization, search).with_only_columns(memberships.c.id)
            ),
        )

    async def member(self, organization: UUID, participant: UUID) -> TeamMember | None:
        row = (
            await self._session.execute(
                eligible_members(organization).where(memberships.c.id == participant)
            )
        ).one_or_none()
        return TeamMember(*row) if row else None

    async def member_count(self, organization: UUID, search: str) -> int:
        return int(
            await self._session.scalar(
                select(func.count()).select_from(eligible_members(organization, search).subquery())
            )
            or 0
        )

    async def count(self, organization: UUID, filters: DashboardFilter, search: str) -> int:
        return int(
            await self._session.scalar(
                select(func.count()).select_from(
                    self._query(organization, filters, search).subquery()
                )
            )
            or 0
        )

    async def attempts(
        self, organization: UUID, filters: DashboardFilter, search: str
    ) -> tuple[TeamAttempt, ...]:
        query = (
            self._query(organization, filters, search)
            .add_columns(simulations.c.participant_membership_id, users.c.display_name)
            .join(
                memberships,
                and_(
                    memberships.c.organization_id == simulations.c.organization_id,
                    memberships.c.id == simulations.c.participant_membership_id,
                ),
            )
            .join(users, users.c.id == memberships.c.user_id)
            .order_by(simulations.c.started_at.desc(), simulations.c.id.desc())
            .limit(SAMPLE_LIMIT)
        )
        rows = (await self._session.execute(query)).mappings()
        return tuple(
            TeamAttempt(
                TeamMember(row["participant_membership_id"], row["display_name"]),
                attempt_from_row(row),
            )
            for row in rows
        )

    async def members(
        self, organization: UUID, filters: DashboardFilter, search: str
    ) -> tuple[MemberSummary, ...]:
        stats = (
            self._query(organization, filters, search)
            .with_only_columns(
                simulations.c.participant_membership_id,
                func.count().label("attempts"),
                func.max(simulations.c.started_at).label("last_at"),
            )
            .group_by(simulations.c.participant_membership_id)
            .subquery()
        )
        pending = assignment_query(organization, assignments.c.cancelled_at.is_(None)).subquery()
        pending_counts = (
            select(pending.c.participant_membership_id, func.count().label("pending"))
            .where(pending.c.completed_attempts == 0)
            .group_by(pending.c.participant_membership_id)
            .subquery()
        )
        query = (
            eligible_members(organization, search)
            .add_columns(
                func.coalesce(stats.c.attempts, 0),
                stats.c.last_at,
                func.coalesce(pending_counts.c.pending, 0),
            )
            .outerjoin(stats, stats.c.participant_membership_id == memberships.c.id)
            .outerjoin(
                pending_counts, pending_counts.c.participant_membership_id == memberships.c.id
            )
            .order_by(users.c.display_name, memberships.c.id)
            .limit(PAGE_SIZE)
            .offset((filters.page - 1) * PAGE_SIZE)
        )
        return tuple(
            MemberSummary(TeamMember(row[0], row[1]), row[2], row[3], 0, row[4])
            for row in (await self._session.execute(query))
        )

    async def participant(self, organization: UUID, participant: UUID) -> ParticipantAnalytics:
        if self._context is None or self._context.organization_id != organization:
            raise AccessDenied("Falta contexto de equipo.")
        reader = SqlParticipantAnalytics(self._session)
        await reader.set_team_participant(self._context, participant)
        return reader

    async def assignments(
        self, organization: UUID, search: str, page: int
    ) -> tuple[AssignmentView, ...]:
        query = (
            assignment_query(
                organization,
                assignments.c.participant_membership_id.in_(
                    eligible_members(organization, search).with_only_columns(memberships.c.id)
                ),
            )
            .order_by(assignments.c.assigned_at.desc(), assignments.c.id.desc())
            .limit(PAGE_SIZE)
            .offset((page - 1) * PAGE_SIZE)
        )
        return tuple(
            assignment_view(row) for row in (await self._session.execute(query)).mappings()
        )

    async def assignment_count(self, organization: UUID, search: str) -> int:
        return int(
            await self._session.scalar(
                select(func.count())
                .select_from(assignments)
                .where(
                    assignments.c.organization_id == organization,
                    assignments.c.participant_membership_id.in_(
                        eligible_members(organization, search).with_only_columns(memberships.c.id)
                    ),
                )
            )
            or 0
        )

    async def versions(self, organization: UUID) -> tuple[AssignmentVersion, ...]:
        rows = await self._session.execute(
            select(
                versions.c.id, versions.c.scenario_id, scenarios.c.title, versions.c.version_number
            )
            .join(
                scenarios,
                and_(
                    scenarios.c.organization_id == versions.c.organization_id,
                    scenarios.c.id == versions.c.scenario_id,
                ),
            )
            .where(
                versions.c.organization_id == organization,
                versions.c.sealed,
                scenarios.c.archived_at.is_(None),
            )
            .order_by(scenarios.c.title, versions.c.version_number.desc(), versions.c.id)
            .limit(201)
        )
        return tuple(AssignmentVersion(*row) for row in rows)
