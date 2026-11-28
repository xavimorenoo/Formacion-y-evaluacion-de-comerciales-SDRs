"""Shared SQL projection and validated decoding; no cross-tenant scope is implicit."""

from collections.abc import Mapping
from typing import Any
from uuid import UUID

from pydantic import ValidationError
from sqlalchemy import Select, and_, select
from sqlalchemy.sql.elements import ColumnElement

from app.analytics.domain.models import AssistanceFilter, Attempt, DashboardFilter, EvaluationState
from app.evaluations.domain.models import RUBRIC_VERSION
from app.evaluations.infrastructure.repository import RESULT_ADAPTER
from app.evaluations.infrastructure.tables import evaluation_jobs as jobs
from app.scenarios.infrastructure.tables import scenario_versions as versions
from app.scenarios.infrastructure.tables import scenarios
from app.shared.errors import InvalidInput
from app.simulations.domain.models import Outcome, SimulationStatus
from app.simulations.infrastructure.tables import simulations


def attempt_query(
    organization: UUID, filters: DashboardFilter, participant: ColumnElement[bool]
) -> Select[Any]:
    query = (
        select(
            simulations.c.id.label("simulation_id"),
            simulations.c.scenario_version_id,
            simulations.c.active_branch_id,
            simulations.c.revision,
            simulations.c.started_at,
            simulations.c.ended_at,
            simulations.c.status,
            simulations.c.outcome,
            simulations.c.coach_intervention_id,
            versions.c.scenario_id,
            versions.c.version_number,
            versions.c.content_hash,
            scenarios.c.title,
            jobs.c.status.label("evaluation_status"),
            jobs.c.result,
        )
        .select_from(
            simulations.join(
                versions,
                and_(
                    simulations.c.organization_id == versions.c.organization_id,
                    simulations.c.scenario_version_id == versions.c.id,
                ),
            )
            .join(
                scenarios,
                and_(
                    scenarios.c.organization_id == versions.c.organization_id,
                    scenarios.c.id == versions.c.scenario_id,
                ),
            )
            .outerjoin(
                jobs,
                and_(
                    jobs.c.organization_id == simulations.c.organization_id,
                    jobs.c.simulation_id == simulations.c.id,
                    jobs.c.branch_id == simulations.c.active_branch_id,
                    jobs.c.scenario_version_id == simulations.c.scenario_version_id,
                    jobs.c.final_revision == simulations.c.revision,
                    jobs.c.rubric_version == RUBRIC_VERSION,
                ),
            )
        )
        .where(
            simulations.c.organization_id == organization,
            participant,
            simulations.c.started_at >= filters.since,
            simulations.c.started_at < filters.until,
        )
    )
    if filters.scenario_id:
        query = query.where(versions.c.scenario_id == filters.scenario_id)
    if filters.assistance is not AssistanceFilter.ALL:
        query = query.where(
            jobs.c.result["metrics"]["assisted"].as_boolean()
            == (filters.assistance is AssistanceFilter.ASSISTED)
        )
    return query


def attempt_from_row(row: Mapping[Any, Any]) -> Attempt:
    result = None
    status = EvaluationState(row["evaluation_status"] or "NOT_REQUESTED")
    if row["result"] is not None:
        try:
            result = RESULT_ADAPTER.validate_python(row["result"])
        except (ValidationError, InvalidInput):
            status = EvaluationState.INVALID
        if result and (
            result.simulation_id != row["simulation_id"]
            or result.branch_id != row["active_branch_id"]
            or result.final_revision != row["revision"]
            or result.rubric_version != RUBRIC_VERSION
            or result.scenario_content_hash != row["content_hash"]
            or row["status"] != "ENDED"
            or row["coach_intervention_id"] is not None
        ):
            result, status = None, EvaluationState.INVALID
    return Attempt(
        row["simulation_id"],
        row["scenario_id"],
        row["scenario_version_id"],
        row["title"],
        row["version_number"],
        row["started_at"],
        row["ended_at"],
        SimulationStatus(row["status"]),
        Outcome(row["outcome"]) if row["outcome"] else None,
        row["coach_intervention_id"] is not None,
        status,
        result,
    )
