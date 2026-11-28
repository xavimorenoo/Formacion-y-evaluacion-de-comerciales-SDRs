from dataclasses import asdict
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from sqlalchemy import insert, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.analytics.domain.models import DashboardFilter
from app.analytics.domain.team import TeamAttempt, TeamMember
from app.analytics.infrastructure.read_models import attempt_from_row, attempt_query
from app.hiring.domain.models import (
    Assessment,
    AssessmentSlot,
    AssessmentView,
    ResultsPolicy,
    SlotView,
)
from app.hiring.infrastructure.tables import assessments, slots
from app.organizations.domain.models import OrganizationContext
from app.organizations.domain.roles import Permission
from app.organizations.infrastructure.tables import membership_roles, memberships
from app.scenarios.infrastructure.serialization import public_brief_from_data
from app.scenarios.infrastructure.tables import scenario_versions, scenarios
from app.shared.persistence.context import set_context
from app.simulations.infrastructure.tables import simulations


class SqlHiring:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._context: OrganizationContext | None = None

    async def set_context(self, context: OrganizationContext) -> None:
        self._context = context
        await set_context(
            self._session,
            user_id=str(context.user_id),
            organization_id=str(context.organization_id),
            can_manage_hiring=str(Permission.HIRING_MANAGE in context.permissions).lower(),
            hiring_profile="true",
        )

    async def create(self, assessment: Assessment, battery: tuple[AssessmentSlot, ...]) -> None:
        await self._session.execute(insert(assessments).values(**asdict(assessment)))
        await self._session.execute(
            insert(slots),
            [asdict(slot) | {"organization_id": assessment.organization_id} for slot in battery],
        )

    async def get(
        self, organization: UUID, assessment: UUID, *, lock: bool = False
    ) -> Assessment | None:
        statement = select(assessments).where(
            assessments.c.organization_id == organization, assessments.c.id == assessment
        )
        if lock:
            statement = statement.with_for_update()
        row = (await self._session.execute(statement)).mappings().one_or_none()
        return (
            Assessment(**(dict(row) | {"results_policy": ResultsPolicy(row["results_policy"])}))
            if row
            else None
        )

    async def invitation(self, digest: str) -> Assessment | None:
        await set_context(self._session, invitation_hash=digest)
        row = (
            (
                await self._session.execute(
                    select(assessments).where(assessments.c.token_hash == digest)
                )
            )
            .mappings()
            .one_or_none()
        )
        return (
            Assessment(**(dict(row) | {"results_policy": ResultsPolicy(row["results_policy"])}))
            if row
            else None
        )

    async def claim(self, assessment: Assessment, actor: UUID, now: datetime) -> UUID:
        await set_context(self._session, can_claim_candidate="true")
        member = await self._session.scalar(
            select(memberships.c.id).where(
                memberships.c.organization_id == assessment.organization_id,
                memberships.c.user_id == actor,
            )
        )
        if member is None:
            member = uuid4()
            await self._session.execute(
                insert(memberships).values(
                    id=member,
                    organization_id=assessment.organization_id,
                    user_id=actor,
                    active=True,
                )
            )
            await self._session.execute(
                insert(membership_roles).values(
                    organization_id=assessment.organization_id,
                    membership_id=member,
                    role_code="Candidate",
                )
            )
        await self._session.execute(
            update(assessments)
            .where(
                assessments.c.id == assessment.id,
                assessments.c.organization_id == assessment.organization_id,
            )
            .values(participant_membership_id=member, accepted_at=now)
        )
        await set_context(self._session, can_claim_candidate="false", invitation_hash="")
        return member

    async def revoke(self, organization: UUID, assessment: UUID, now: datetime) -> None:
        await self._session.execute(
            update(assessments)
            .where(
                assessments.c.organization_id == organization,
                assessments.c.id == assessment,
                assessments.c.revoked_at.is_(None),
            )
            .values(revoked_at=now)
        )

    async def list_views(self, organization: UUID | None, page: int) -> tuple[AssessmentView, ...]:
        statement = (
            select(assessments.c.id, assessments.c.organization_id)
            .order_by(assessments.c.created_at.desc(), assessments.c.id)
            .limit(20)
            .offset((page - 1) * 20)
        )
        if organization is not None:
            statement = statement.where(assessments.c.organization_id == organization)
        result = []
        for row in (await self._session.execute(statement)).all():
            if organization is None and self._context is not None:
                await self.set_context(
                    OrganizationContext(
                        self._context.user_id, row.organization_id, self._context.permissions
                    )
                )
            view = await self.view(row.organization_id, row.id)
            if view is not None:
                result.append(view)
        return tuple(result)

    async def view(self, organization: UUID, assessment: UUID) -> AssessmentView | None:
        item = await self.get(organization, assessment)
        if item is None:
            return None
        rows = (
            (
                await self._session.execute(
                    select(
                        slots,
                        scenarios.c.title,
                        scenarios.c.archived_at,
                        scenario_versions.c.version_number.label("number"),
                        scenario_versions.c.public_brief,
                        simulations.c.status,
                    )
                    .join(
                        scenario_versions,
                        (scenario_versions.c.organization_id == slots.c.organization_id)
                        & (scenario_versions.c.id == slots.c.scenario_version_id),
                    )
                    .join(
                        scenarios,
                        (scenarios.c.organization_id == slots.c.organization_id)
                        & (scenarios.c.id == scenario_versions.c.scenario_id),
                    )
                    .outerjoin(
                        simulations,
                        (simulations.c.organization_id == slots.c.organization_id)
                        & (simulations.c.id == slots.c.simulation_id),
                    )
                    .where(
                        slots.c.organization_id == organization, slots.c.assessment_id == assessment
                    )
                    .order_by(slots.c.position)
                )
            )
            .mappings()
            .all()
        )
        views = tuple(
            SlotView(
                row["id"],
                row["scenario_version_id"],
                row["title"],
                row["number"],
                row["position"],
                row["simulation_id"],
                row["status"] or "NOT_STARTED",
                public_brief_from_data(row["public_brief"]),
                row["archived_at"] is None,
            )
            for row in rows
        )
        now = datetime.now(item.expires_at.tzinfo)
        status = (
            "REVOKED"
            if item.revoked_at
            else "EXPIRED"
            if now >= item.expires_at
            else "INVITED"
            if not item.accepted_at
            else "COMPLETED"
            if len(views) in (2, 3) and all(v.status == "ENDED" for v in views)
            else "IN_PROGRESS"
        )
        return AssessmentView(
            item.id,
            organization,
            item.candidate_name,
            item.email,
            item.expires_at,
            item.results_policy,
            status,
            item.accepted_at,
            views,
        )

    async def slot(
        self, organization: UUID, assessment: UUID, slot: UUID, *, lock: bool = False
    ) -> AssessmentSlot | None:
        statement = select(slots).where(
            slots.c.organization_id == organization,
            slots.c.assessment_id == assessment,
            slots.c.id == slot,
        )
        if lock:
            statement = statement.with_for_update()
        row = (await self._session.execute(statement)).mappings().one_or_none()
        return (
            AssessmentSlot(
                row["id"],
                row["assessment_id"],
                row["scenario_version_id"],
                row["position"],
                row["simulation_id"],
            )
            if row
            else None
        )

    async def bind(self, organization: UUID, slot: UUID, simulation: UUID) -> None:
        await self._session.execute(
            update(slots)
            .where(
                slots.c.organization_id == organization,
                slots.c.id == slot,
                slots.c.simulation_id.is_(None),
            )
            .values(simulation_id=simulation)
        )

    async def scope(
        self,
        context: OrganizationContext,
        slot: AssessmentSlot,
        simulation: UUID | None = None,
        *,
        report: bool = False,
    ) -> None:
        await self.set_context(context)
        member = await self._session.scalar(
            select(memberships.c.id).where(
                memberships.c.organization_id == context.organization_id,
                memberships.c.user_id == context.user_id,
                memberships.c.active,
            )
        )
        await set_context(
            self._session,
            membership_id=str(member) if member else "",
            hiring_slot_id=str(slot.id),
            hiring_simulation_id=str(simulation or slot.simulation_id or ""),
            hiring_version_id=str(slot.scenario_version_id),
            hiring_report=str(report).lower(),
        )

    async def for_simulation(
        self, organization: UUID, simulation: UUID
    ) -> tuple[Assessment, AssessmentSlot] | None:
        row = (
            await self._session.execute(
                select(slots.c.id, slots.c.assessment_id).where(
                    slots.c.organization_id == organization, slots.c.simulation_id == simulation
                )
            )
        ).one_or_none()
        if row is None:
            return None
        assessment = await self.get(organization, row.assessment_id)
        slot = await self.slot(organization, row.assessment_id, row.id)
        return (assessment, slot) if assessment and slot else None

    async def comparison_entries(
        self, organization: UUID, selected: tuple[UUID, ...]
    ) -> tuple[TeamAttempt, ...]:
        filters = DashboardFilter(
            datetime(2000, 1, 1, tzinfo=UTC), datetime.now(UTC) + timedelta(days=1)
        )
        query = (
            attempt_query(organization, filters, simulations.c.id == slots.c.simulation_id)
            .join(
                slots,
                (slots.c.organization_id == simulations.c.organization_id)
                & (slots.c.simulation_id == simulations.c.id),
            )
            .join(
                assessments,
                (assessments.c.organization_id == slots.c.organization_id)
                & (assessments.c.id == slots.c.assessment_id),
            )
            .add_columns(
                assessments.c.participant_membership_id.label("candidate_id"),
                assessments.c.candidate_name,
            )
            .where(assessments.c.id.in_(selected))
        )
        return tuple(
            TeamAttempt(
                TeamMember(row["candidate_id"], row["candidate_name"]), attempt_from_row(row)
            )
            for row in (await self._session.execute(query)).mappings().all()
        )
