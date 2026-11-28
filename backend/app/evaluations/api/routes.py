from dataclasses import replace
from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict

from app.evaluations.application.ports import EvaluationJob, JobStatus
from app.evaluations.application.report import PostCallReports
from app.evaluations.application.service import EvaluationService
from app.evaluations.domain.models import EvaluationResult
from app.evaluations.domain.report import PostCallReport
from app.scenarios.domain.models import utc_now
from app.shared.errors import DependencyUnavailable
from app.shared.http.session import RequestServices, SessionDependency
from app.voice.domain.timings import voice_statistics


class EvaluationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    simulation_id: UUID
    branch_id: UUID
    rubric_version: int
    final_revision: int
    status: JobStatus
    attempts: int
    created_at: datetime
    completed_at: datetime | None
    error_code: str | None
    result: EvaluationResult | None


def build_evaluation_router(authenticated: SessionDependency) -> APIRouter:
    router = APIRouter(
        prefix="/v1/organizations/{organization_id}/simulations/{simulation_id}/evaluation",
        tags=["evaluations"],
    )
    services_type = Annotated[RequestServices, Depends(authenticated)]

    @router.post("", status_code=202, response_model=EvaluationResponse)
    async def request_evaluation(
        organization_id: UUID, simulation_id: UUID, services: services_type
    ) -> EvaluationResponse:
        job = await _service(services).request(
            services.user.id, organization_id, simulation_id, utc_now()
        )
        return _response(job)

    @router.get("", response_model=EvaluationResponse | None)
    async def get_evaluation(
        organization_id: UUID, simulation_id: UUID, services: services_type
    ) -> EvaluationResponse | None:
        job = await _service(services).get(services.user.id, organization_id, simulation_id)
        return _response(job) if job is not None else None

    return router


def build_report_router(authenticated: SessionDependency) -> APIRouter:
    router = APIRouter(
        prefix="/v1/organizations/{organization_id}/simulations/{simulation_id}/report",
        tags=["evaluations"],
    )

    @router.get("", response_model=PostCallReport)
    async def report(
        organization_id: UUID,
        simulation_id: UUID,
        services: Annotated[RequestServices, Depends(authenticated, scope="function")],
    ) -> PostCallReport:
        if services.evaluations is None:
            raise DependencyUnavailable("El informe todavía no está configurado.")
        result = await PostCallReports(
            services.simulations,
            services.scenarios,
            services.evaluations,
            services.organizations,
        ).get(services.user.id, organization_id, simulation_id)
        if services.voice is not None:
            turns = tuple(turn.id for turn in result.turns if turn.text.strip())
            timings = await services.voice.timings(organization_id, simulation_id, turns)
            result = replace(result, voice_statistics=voice_statistics(turns, timings))
        return result

    return router


def _service(services: RequestServices) -> EvaluationService:
    if services.evaluations is None:
        raise DependencyUnavailable("La evaluación todavía no está configurada.")
    return EvaluationService(services.evaluations, services.simulations, services.organizations)


def _response(job: EvaluationJob) -> EvaluationResponse:
    return EvaluationResponse.model_validate(job)
