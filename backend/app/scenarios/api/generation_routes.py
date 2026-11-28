"""Authenticated generation uses short sessions on each side of the provider."""

from typing import Annotated, Literal, Protocol
from uuid import UUID

from fastapi import APIRouter, Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import Field

from app.identity.domain.models import VerifiedIdentity
from app.scenarios.api.schemas import ScenarioBuilderResponse, StrictModel
from app.scenarios.application.builder import ScenarioBuilderDetail
from app.scenarios.application.generation import GenerationBrief
from app.scenarios.domain.models import DifficultyPreset
from app.shared.errors import AuthenticationRequired


class GenerationRequest(StrictModel):
    description: str = Field(min_length=20, max_length=3000)
    difficulty: Literal["EASY", "MEDIUM", "HARD"]


class ScenarioGenerationAccess(Protocol):
    async def verify(self, token: str) -> VerifiedIdentity: ...
    async def generate_scenario(
        self, identity: VerifiedIdentity, organization: UUID, brief: GenerationBrief
    ) -> ScenarioBuilderDetail: ...


def build_generation_router(sessions: ScenarioGenerationAccess) -> APIRouter:
    router = APIRouter(prefix="/v1/organizations/{organization_id}/scenarios", tags=["scenarios"])
    bearer = HTTPBearer(auto_error=False)

    @router.post("/generate-draft", status_code=201)
    async def generate(
        organization_id: UUID,
        body: GenerationRequest,
        credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
    ) -> ScenarioBuilderResponse:
        if credentials is None:
            raise AuthenticationRequired("Inicia sesión para continuar.")
        identity = await sessions.verify(credentials.credentials)
        result = await sessions.generate_scenario(
            identity,
            organization_id,
            GenerationBrief(body.description, DifficultyPreset(body.difficulty)),
        )
        return ScenarioBuilderResponse.from_result(result)

    return router
