"""Generate outside SQL transactions; reauthorize before creating a private draft."""

import asyncio
from collections.abc import Callable
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol
from uuid import UUID

from app.organizations.application.organizations import OrganizationAccess
from app.organizations.application.ports import OrganizationRepository
from app.organizations.domain.roles import Permission
from app.scenarios.application.builder import DraftChanges, ScenarioBuilder, ScenarioBuilderDetail
from app.scenarios.application.ports import ScenarioRepository
from app.scenarios.domain.generation import GenerationMetadata
from app.scenarios.domain.models import DifficultyPreset
from app.shared.errors import DependencyUnavailable, InvalidInput


@dataclass(frozen=True, slots=True)
class GenerationBrief:
    description: str
    difficulty: DifficultyPreset

    def __post_init__(self) -> None:
        if self.description != self.description.strip() or not 20 <= len(self.description) <= 3000:
            raise InvalidInput("Describe la situación en entre 20 y 3000 caracteres.")
        if self.difficulty is DifficultyPreset.CUSTOM:
            raise InvalidInput("Selecciona dificultad fácil, media o difícil.")


@dataclass(frozen=True, slots=True)
class GeneratedContent:
    changes: DraftChanges
    metadata: GenerationMetadata


class ScenarioGenerationPort(Protocol):
    async def generate(self, brief: GenerationBrief, organization: UUID) -> GeneratedContent: ...


@dataclass(frozen=True, slots=True)
class GenerationSession:
    actor: UUID
    organizations: OrganizationRepository
    scenarios: ScenarioRepository


class ScenarioGenerationWorkflow:
    def __init__(self, generator: ScenarioGenerationPort, timeout_seconds: float = 45) -> None:
        self._generator = generator
        self._timeout = timeout_seconds

    async def generate(
        self,
        transaction: Callable[[], AbstractAsyncContextManager[GenerationSession]],
        organization: UUID,
        brief: GenerationBrief,
        clock: Callable[[], datetime],
    ) -> ScenarioBuilderDetail:
        async with transaction() as session:
            await OrganizationAccess(session.organizations).authorize(
                session.actor, organization, Permission.SCENARIO_MANAGE
            )
        try:
            async with asyncio.timeout(self._timeout):
                content = await self._generator.generate(brief, organization)
        except TimeoutError as error:
            raise DependencyUnavailable(
                "La generación ha agotado su tiempo. No se ha creado ningún borrador."
            ) from error
        async with transaction() as session:
            access = OrganizationAccess(session.organizations)
            await access.authorize(session.actor, organization, Permission.SCENARIO_MANAGE)
            await session.organizations.lock_organization(organization)
            await access.authorize(session.actor, organization, Permission.SCENARIO_MANAGE)
            return await ScenarioBuilder(session.scenarios, session.organizations).create_generated(
                session.actor,
                organization,
                content.changes,
                content.metadata,
                clock(),
            )
