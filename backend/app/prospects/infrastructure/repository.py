from datetime import datetime
from typing import cast
from uuid import UUID

from sqlalchemy import insert, select
from sqlalchemy.engine import RowMapping
from sqlalchemy.ext.asyncio import AsyncSession

from app.organizations.domain.models import OrganizationContext
from app.organizations.domain.roles import Permission
from app.prospects.domain.models import PersonaProfile, ProspectPersona, ResponseStyle
from app.prospects.infrastructure.tables import prospect_personas
from app.shared.persistence.context import set_context


class SqlProspectPersonas:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def set_context(self, context: OrganizationContext) -> None:
        await set_context(
            self._session,
            user_id=str(context.user_id),
            organization_id=str(context.organization_id),
            can_read_scenarios=str(Permission.SCENARIO_READ in context.permissions).lower(),
            can_manage_scenarios=str(Permission.SCENARIO_MANAGE in context.permissions).lower(),
            can_publish_scenarios=str(Permission.SCENARIO_PUBLISH in context.permissions).lower(),
        )

    async def add(self, persona: ProspectPersona) -> None:
        profile = persona.profile
        await self._session.execute(
            insert(prospect_personas).values(
                id=persona.id,
                organization_id=persona.organization_id,
                name=profile.name,
                personality=profile.personality,
                response_style=profile.response_style.value,
                initial_patience=profile.initial_patience,
                skepticism=profile.skepticism,
                verbosity=profile.verbosity,
                pitch_sensitivity=profile.pitch_sensitivity,
                interruption_tolerance=profile.interruption_tolerance,
                technical_level=profile.technical_level,
                economic_focus=profile.economic_focus,
                resistance=profile.resistance,
                created_by=persona.created_by,
                created_at=persona.created_at,
                archived_at=persona.archived_at,
            )
        )

    async def list(self, organization_id: UUID) -> list[ProspectPersona]:
        rows = (
            (
                await self._session.execute(
                    select(prospect_personas)
                    .where(prospect_personas.c.organization_id == organization_id)
                    .order_by(prospect_personas.c.name, prospect_personas.c.id)
                )
            )
            .mappings()
            .all()
        )
        return [_from_row(row) for row in rows]


def _from_row(row: RowMapping) -> ProspectPersona:
    profile = PersonaProfile(
        name=cast(str, row["name"]),
        personality=cast(str, row["personality"]),
        response_style=ResponseStyle(cast(str, row["response_style"])),
        initial_patience=cast(int, row["initial_patience"]),
        skepticism=cast(int, row["skepticism"]),
        verbosity=cast(int, row["verbosity"]),
        pitch_sensitivity=cast(int, row["pitch_sensitivity"]),
        interruption_tolerance=cast(int, row["interruption_tolerance"]),
        technical_level=cast(int, row["technical_level"]),
        economic_focus=cast(int, row["economic_focus"]),
        resistance=cast(int, row["resistance"]),
    )
    return ProspectPersona(
        id=cast(UUID, row["id"]),
        organization_id=cast(UUID, row["organization_id"]),
        profile=profile,
        created_by=cast(UUID, row["created_by"]),
        created_at=cast(datetime, row["created_at"]),
        archived_at=cast(datetime | None, row["archived_at"]),
    )
