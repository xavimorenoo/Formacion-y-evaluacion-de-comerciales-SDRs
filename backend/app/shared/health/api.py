"""HTTP presentation and DTOs for application health."""

from typing import Literal

from fastapi import APIRouter, Response, status
from pydantic import BaseModel

from app.shared.health.readiness import CheckReadiness


class LivenessResponse(BaseModel):
    status: Literal["ok"] = "ok"
    service: str


class DependencyResponse(BaseModel):
    name: str
    ready: bool


class ReadinessResponse(BaseModel):
    status: Literal["ready", "not_ready"]
    checks: list[DependencyResponse]


def build_health_router(readiness: CheckReadiness, service_name: str) -> APIRouter:
    router = APIRouter(tags=["health"])

    @router.get("/health", response_model=LivenessResponse)
    async def health(response: Response) -> LivenessResponse:
        response.headers["Cache-Control"] = "no-store"
        return LivenessResponse(service=service_name)

    @router.get(
        "/ready",
        response_model=ReadinessResponse,
        responses={503: {"model": ReadinessResponse, "description": "Application is not ready"}},
    )
    async def ready(response: Response) -> ReadinessResponse:
        report = await readiness.execute()
        response.headers["Cache-Control"] = "no-store"
        if not report.is_ready:
            response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return ReadinessResponse(
            status="ready" if report.is_ready else "not_ready",
            checks=[
                DependencyResponse(name=check.name, ready=check.ready) for check in report.checks
            ],
        )

    return router
