"""Public HTTP and realtime representations for text simulations."""

from datetime import datetime
from typing import Literal, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.coaching.domain.models import CoachAction, CoachMode, CoachTrigger
from app.scenarios.api.schemas import PublicBriefSchema
from app.scenarios.domain.models import DifficultyPreset
from app.simulations.application.service import SimulationExperience
from app.simulations.application.training import PracticeBriefing
from app.simulations.domain.models import LossReason, Outcome, SimulationStatus, Speaker


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class PracticeSummaryResponse(BaseModel):
    scenario_id: UUID
    scenario_version_id: UUID
    version_number: int
    title: str
    description: str
    company_name: str
    sector: str
    prospect_role: str
    difficulty: DifficultyPreset
    time_limit_seconds: int | None

    @classmethod
    def from_domain(cls, value: PracticeBriefing) -> Self:
        return cls(
            scenario_id=value.scenario_id,
            scenario_version_id=value.scenario_version_id,
            version_number=value.version_number,
            title=value.title,
            description=value.description,
            company_name=value.public_brief.company_name,
            sector=value.public_brief.sector,
            prospect_role=value.public_brief.prospect_role,
            difficulty=value.difficulty.preset,
            time_limit_seconds=value.difficulty.time_limit_seconds,
        )


class TrainingCatalogResponse(BaseModel):
    scenarios: list[PracticeSummaryResponse]


class BriefingResponse(BaseModel):
    scenario_id: UUID
    scenario_version_id: UUID
    version_number: int
    title: str
    description: str
    public_brief: PublicBriefSchema
    difficulty: DifficultyPreset
    time_limit_seconds: int | None
    published_at: datetime

    @classmethod
    def from_domain(cls, value: PracticeBriefing) -> Self:
        return cls(
            scenario_id=value.scenario_id,
            scenario_version_id=value.scenario_version_id,
            version_number=value.version_number,
            title=value.title,
            description=value.description,
            public_brief=PublicBriefSchema.from_domain(value.public_brief),
            difficulty=value.difficulty.preset,
            time_limit_seconds=value.difficulty.time_limit_seconds,
            published_at=value.published_at,
        )


class StartSimulationRequest(StrictModel):
    scenario_version_id: UUID
    pain_hypothesis: str = Field(min_length=1, max_length=2000)
    coach_mode: CoachMode = CoachMode.OFF


class CoachingRequest(StrictModel):
    command_id: UUID
    expected_revision: int = Field(ge=1)
    action: CoachAction
    intervention_id: UUID | None = None
    mode: CoachMode | None = None


class CoachInterventionResponse(BaseModel):
    id: UUID
    trigger: CoachTrigger
    explanation: str
    recommendation: str
    quote: str
    created_at: datetime


class EndSimulationRequest(StrictModel):
    expected_revision: int = Field(ge=1)


class SimulationTurnResponse(BaseModel):
    id: UUID
    turn_index: int
    speaker: Speaker
    text: str
    active_seconds: int
    created_at: datetime


class SimulationSessionResponse(BaseModel):
    id: UUID
    scenario_version_id: UUID
    status: SimulationStatus
    revision: int
    pain_hypothesis: str
    started_at: datetime
    ended_at: datetime | None
    outcome: Outcome | None
    loss_reason: LossReason | None
    scenario_title: str
    scenario_description: str
    public_brief: PublicBriefSchema
    difficulty: DifficultyPreset
    time_limit_seconds: int | None
    turns: list[SimulationTurnResponse]
    provider_mode: Literal["fake", "compatible"]
    excluded_seconds: float
    clock_paused_at: datetime | None
    clock_pause_until: datetime | None
    coach_mode: CoachMode
    coach_pause_started_at: datetime | None
    coach_intervention: CoachInterventionResponse | None
    branch_id: UUID
    rewind_count: int
    practice_seconds: int

    @classmethod
    def from_experience(cls, value: SimulationExperience) -> Self:
        simulation = value.replay.simulation
        return cls(
            id=simulation.id,
            scenario_version_id=simulation.scenario_version_id,
            status=simulation.status,
            revision=simulation.revision,
            pain_hypothesis=simulation.pain_hypothesis,
            started_at=simulation.started_at,
            ended_at=simulation.ended_at,
            outcome=simulation.outcome,
            loss_reason=simulation.loss_reason,
            scenario_title=value.scenario_title,
            scenario_description=value.scenario_description,
            public_brief=PublicBriefSchema.from_domain(value.public_brief),
            difficulty=value.difficulty.preset,
            time_limit_seconds=value.difficulty.time_limit_seconds,
            provider_mode=value.provider_mode,
            excluded_seconds=simulation.excluded_seconds,
            clock_paused_at=simulation.clock_paused_at,
            clock_pause_until=simulation.clock_pause_until,
            coach_mode=simulation.coach_mode,
            coach_pause_started_at=simulation.coach_pause_started_at,
            coach_intervention=CoachInterventionResponse.model_validate(
                value.intervention, from_attributes=True
            )
            if value.intervention
            else None,
            branch_id=simulation.active_branch_id,
            rewind_count=simulation.rewind_count,
            practice_seconds=simulation.practice_seconds,
            turns=[
                SimulationTurnResponse.model_validate(item, from_attributes=True)
                for item in value.replay.turns
            ],
        )


class RealtimeAuthentication(StrictModel):
    type: str = Field(pattern="^authenticate$")
    access_token: str = Field(min_length=1, max_length=8192)


class RealtimeTurn(StrictModel):
    type: str = Field(pattern="^turn$")
    command_id: UUID
    expected_revision: int = Field(ge=1)
    text: str = Field(min_length=1, max_length=2000)
    voice_capture_id: UUID | None = None


class RealtimePing(StrictModel):
    type: str = Field(pattern="^ping$")


class RealtimeSync(StrictModel):
    type: str = Field(pattern="^sync$")
