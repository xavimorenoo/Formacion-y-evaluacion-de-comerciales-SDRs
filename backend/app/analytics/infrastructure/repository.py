"""Bounded own-participant queries, using ordinary invoker/RLS permissions."""

from typing import Any
from uuid import UUID

from sqlalchemy import Select, and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.analytics.domain.models import (
    AssignedScenario,
    Attempt,
    DashboardFilter,
    ScenarioOption,
)
from app.analytics.infrastructure.read_models import attempt_from_row, attempt_query
from app.analytics.infrastructure.tables import scenario_assignments as assignments
from app.organizations.domain.models import OrganizationContext
from app.organizations.domain.roles import Permission
from app.organizations.infrastructure.tables import membership_roles, memberships
from app.scenarios.infrastructure.repository import SqlScenarios
from app.scenarios.infrastructure.tables import scenario_versions as versions
from app.scenarios.infrastructure.tables import scenarios
from app.shared.errors import AccessDenied, ResourceNotFound
from app.simulations.infrastructure.repository import SqlSimulations
from app.simulations.infrastructure.tables import simulations


class SqlParticipantAnalytics:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._membership: UUID | None = None

    async def set_context(self, context: OrganizationContext) -> None:
        await SqlSimulations(self._session).set_context(context)
        await SqlScenarios(self._session).set_context(context)
        self._membership = await self._session.scalar(
            select(memberships.c.id).where(
                memberships.c.organization_id == context.organization_id,
                memberships.c.user_id == context.user_id,
                memberships.c.active,
            )
        )
        if self._membership is None:
            raise ResourceNotFound("La organización no está disponible.")

    async def set_team_participant(self, context: OrganizationContext, participant: UUID) -> None:
        if Permission.ANALYTICS_READ_TEAM not in context.permissions:
            raise AccessDenied("No puedes consultar el equipo.")
        await self.set_context(context)
        eligible = await self._session.scalar(
            select(memberships.c.id).where(
                memberships.c.organization_id == context.organization_id,
                memberships.c.id == participant,
                memberships.c.active,
                select(membership_roles.c.membership_id)
                .where(
                    membership_roles.c.organization_id == context.organization_id,
                    membership_roles.c.membership_id == participant,
                    membership_roles.c.role_code == "SDR",
                )
                .exists(),
            )
        )
        if eligible is None:
            raise ResourceNotFound("El SDR no está disponible.")
        from app.shared.persistence.context import set_context

        await set_context(self._session, can_read_team_analytics="true")
        self._membership = participant

    def _query(self, organization: UUID, filters: DashboardFilter) -> Select[Any]:
        return attempt_query(
            organization, filters, simulations.c.participant_membership_id == self._membership
        )

    async def count(self, organization_id: UUID, filters: DashboardFilter) -> int:
        count = await self._session.scalar(
            select(func.count()).select_from(self._query(organization_id, filters).subquery())
        )
        return int(count or 0)

    async def attempts(
        self, organization_id: UUID, filters: DashboardFilter, limit: int, offset: int = 0
    ) -> tuple[Attempt, ...]:
        rows = (
            await self._session.execute(
                self._query(organization_id, filters)
                .order_by(simulations.c.started_at.desc(), simulations.c.id.desc())
                .limit(limit)
                .offset(offset)
            )
        ).mappings()
        return tuple(attempt_from_row(row) for row in rows)

    async def scenarios(self, organization_id: UUID) -> tuple[ScenarioOption, ...]:
        rows = (
            await self._session.execute(
                select(scenarios.c.id, scenarios.c.title)
                .distinct()
                .join(
                    versions,
                    and_(
                        versions.c.organization_id == scenarios.c.organization_id,
                        versions.c.scenario_id == scenarios.c.id,
                    ),
                )
                .join(
                    simulations,
                    and_(
                        simulations.c.organization_id == versions.c.organization_id,
                        simulations.c.scenario_version_id == versions.c.id,
                    ),
                )
                .where(
                    simulations.c.organization_id == organization_id,
                    simulations.c.participant_membership_id == self._membership,
                )
                .order_by(scenarios.c.title, scenarios.c.id)
            )
        ).mappings()
        return tuple(ScenarioOption(row["id"], row["title"]) for row in rows)

    async def assignments(self, organization_id: UUID) -> tuple[AssignedScenario, ...]:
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
        rows = (
            await self._session.execute(
                select(
                    assignments,
                    scenarios.c.title,
                    scenarios.c.archived_at,
                    versions.c.scenario_id,
                    versions.c.version_number,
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
                .where(
                    assignments.c.organization_id == organization_id,
                    assignments.c.participant_membership_id == self._membership,
                    assignments.c.cancelled_at.is_(None),
                )
                .order_by(assignments.c.due_at.asc().nulls_last(), assignments.c.id)
            )
        ).mappings()
        return tuple(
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
            )
            for row in rows
        )
