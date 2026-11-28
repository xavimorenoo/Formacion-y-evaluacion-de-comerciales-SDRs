"""Strict transport schemas for scenario drafts and version publication."""

from datetime import datetime
from typing import Any, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.organizations.domain.roles import Permission
from app.prospects.domain.models import PersonaProfile, ResponseStyle
from app.scenarios.application.builder import DraftChanges, ScenarioBuilderDetail, ScenarioCatalog
from app.scenarios.domain.conditions import condition_from_data, condition_to_data
from app.scenarios.domain.generation import GeneratedOutcome
from app.scenarios.domain.models import (
    AllowedDisclosure,
    DifficultyPreset,
    DifficultySettings,
    FactDependency,
    PublicBrief,
    PublicInformation,
    RequiredProvenance,
    ScenarioDraft,
    ScenarioFact,
    ScenarioObjection,
    ScenarioStatus,
    ScenarioVersion,
    ScenarioVersionSummary,
    SpinLayer,
)


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class PublicInformationSchema(StrictModel):
    key: str = Field(min_length=1, max_length=80, pattern=r"^[A-Za-z0-9_]+$")
    statement: str = Field(min_length=1, max_length=1000)
    source_url: str | None = Field(default=None, max_length=2048)

    def to_domain(self) -> PublicInformation:
        return PublicInformation(self.key, self.statement, self.source_url)


class PublicBriefSchema(StrictModel):
    company_name: str = Field(min_length=1, max_length=160)
    sector: str = Field(min_length=1, max_length=120)
    prospect_name: str = Field(min_length=1, max_length=160)
    prospect_role: str = Field(min_length=1, max_length=160)
    description: str = Field(min_length=1, max_length=2000)
    offered_product: str = Field(min_length=1, max_length=500)
    website: str | None = Field(default=None, max_length=2048)
    employee_count: int | None = Field(default=None, ge=1)
    country: str | None = Field(default=None, max_length=100)
    public_information: list[PublicInformationSchema] = Field(default_factory=list, max_length=50)
    context: list[str] = Field(default_factory=list, max_length=50)

    def to_domain(self) -> PublicBrief:
        return PublicBrief(
            company_name=self.company_name,
            sector=self.sector,
            prospect_name=self.prospect_name,
            prospect_role=self.prospect_role,
            description=self.description,
            offered_product=self.offered_product,
            website=self.website,
            employee_count=self.employee_count,
            country=self.country,
            public_information=tuple(item.to_domain() for item in self.public_information),
            context=tuple(self.context),
        )

    @classmethod
    def from_domain(cls, value: PublicBrief) -> Self:
        return cls.model_validate(value, from_attributes=True)


class PersonaSchema(StrictModel):
    name: str = Field(min_length=1, max_length=120)
    personality: str = Field(min_length=1, max_length=1000)
    response_style: ResponseStyle
    initial_patience: int = Field(ge=0, le=100)
    skepticism: int = Field(ge=0, le=100)
    verbosity: int = Field(ge=0, le=100)
    pitch_sensitivity: int = Field(ge=0, le=100)
    interruption_tolerance: int = Field(ge=0, le=100)
    technical_level: int = Field(ge=0, le=100)
    economic_focus: int = Field(ge=0, le=100)
    resistance: int = Field(ge=0, le=100)

    def to_domain(self) -> PersonaProfile:
        return PersonaProfile(**self.model_dump())

    @classmethod
    def from_domain(cls, value: PersonaProfile) -> Self:
        return cls.model_validate(value, from_attributes=True)


class DifficultySchema(StrictModel):
    preset: DifficultyPreset
    public_information_level: int = Field(ge=0, le=100)
    initial_patience: int = Field(ge=0, le=100)
    time_limit_seconds: int | None = None
    resistance: int = Field(ge=0, le=100)
    required_discovery_depth: int = Field(ge=1, le=20)
    maximum_objections: int = Field(ge=0, le=20)
    unlock_threshold: int = Field(ge=0, le=100)
    maximum_noise_facts: int = Field(ge=0, le=50)
    minimum_unlockable_facts: int = Field(ge=1, le=100)

    def to_domain(self) -> DifficultySettings:
        return DifficultySettings(**self.model_dump())

    @classmethod
    def from_domain(cls, value: DifficultySettings) -> Self:
        return cls.model_validate(value, from_attributes=True)


class FactSchema(StrictModel):
    id: UUID
    key: str = Field(min_length=1, max_length=80, pattern=r"^[A-Za-z0-9_]+$")
    name: str = Field(min_length=1, max_length=160)
    description: str = Field(min_length=1, max_length=2000)
    spin_layer: SpinLayer
    weight: int = Field(ge=0, le=100)
    category: str = Field(min_length=1, max_length=80)
    is_noise: bool
    is_public: bool
    unlock_condition: dict[str, Any] = Field(default_factory=lambda: {"type": "always"})
    allowed_disclosure: AllowedDisclosure
    contradicts_public_fact_key: str | None = Field(default=None, max_length=80)

    def to_domain(self) -> ScenarioFact:
        return ScenarioFact(
            id=self.id,
            key=self.key,
            name=self.name,
            description=self.description,
            spin_layer=self.spin_layer,
            weight=self.weight,
            category=self.category,
            is_noise=self.is_noise,
            is_public=self.is_public,
            unlock_condition=condition_from_data(self.unlock_condition),
            allowed_disclosure=self.allowed_disclosure,
            contradicts_public_fact_key=self.contradicts_public_fact_key,
        )

    @classmethod
    def from_domain(cls, value: ScenarioFact) -> Self:
        return cls(
            id=value.id,
            key=value.key,
            name=value.name,
            description=value.description,
            spin_layer=value.spin_layer,
            weight=value.weight,
            category=value.category,
            is_noise=value.is_noise,
            is_public=value.is_public,
            unlock_condition=condition_to_data(value.unlock_condition),
            allowed_disclosure=value.allowed_disclosure,
            contradicts_public_fact_key=value.contradicts_public_fact_key,
        )


class DependencySchema(StrictModel):
    fact_key: str = Field(min_length=1, max_length=80)
    prerequisite_fact_key: str = Field(min_length=1, max_length=80)
    required_provenance: RequiredProvenance

    def to_domain(self) -> FactDependency:
        return FactDependency(**self.model_dump())


class ObjectionSchema(StrictModel):
    id: UUID
    code: str = Field(min_length=1, max_length=80, pattern=r"^[A-Za-z0-9_]+$")
    statement: str = Field(min_length=1, max_length=1000)
    trigger_condition: dict[str, Any] = Field(default_factory=lambda: {"type": "always"})
    resolution_condition: dict[str, Any] = Field(default_factory=lambda: {"type": "always"})
    allowed_responses: list[str] = Field(min_length=1, max_length=20)
    priority: int = Field(ge=0, le=100)

    def to_domain(self) -> ScenarioObjection:
        return ScenarioObjection(
            id=self.id,
            code=self.code,
            statement=self.statement,
            trigger_condition=condition_from_data(self.trigger_condition),
            resolution_condition=condition_from_data(self.resolution_condition),
            allowed_responses=tuple(self.allowed_responses),
            priority=self.priority,
        )

    @classmethod
    def from_domain(cls, value: ScenarioObjection) -> Self:
        return cls(
            id=value.id,
            code=value.code,
            statement=value.statement,
            trigger_condition=condition_to_data(value.trigger_condition),
            resolution_condition=condition_to_data(value.resolution_condition),
            allowed_responses=list(value.allowed_responses),
            priority=value.priority,
        )


class ScenarioCreate(StrictModel):
    title: str = Field(min_length=1, max_length=160)
    description: str = Field(min_length=1, max_length=2000)


class ScenarioDraftUpdate(StrictModel):
    revision: int = Field(ge=1)
    title: str = Field(min_length=1, max_length=160)
    description: str = Field(min_length=1, max_length=2000)
    public_brief: PublicBriefSchema
    persona: PersonaSchema
    persona_source_id: UUID | None = None
    difficulty: DifficultySchema
    facts: list[FactSchema] = Field(max_length=100)
    dependencies: list[DependencySchema] = Field(max_length=500)
    objections: list[ObjectionSchema] = Field(max_length=20)

    def to_changes(self) -> DraftChanges:
        return DraftChanges(
            title=self.title,
            description=self.description,
            public_brief=self.public_brief.to_domain(),
            persona=self.persona.to_domain(),
            persona_source_id=self.persona_source_id,
            difficulty=self.difficulty.to_domain(),
            facts=tuple(item.to_domain() for item in self.facts),
            dependencies=tuple(item.to_domain() for item in self.dependencies),
            objections=tuple(item.to_domain() for item in self.objections),
        )


class ScenarioStateUpdate(StrictModel):
    archived: bool


class PublishRequest(StrictModel):
    revision: int = Field(ge=1)
    reviewed_generation: bool = False


class OutcomeGuideSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    outcome: GeneratedOutcome
    explanation: str


class GenerationMetadataSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    provider: str
    model: str
    prompt_version: int
    prompt_hash: str
    outcomes: list[OutcomeGuideSchema]
    review_notes: list[str]


class ScenarioSummaryResponse(BaseModel):
    id: UUID
    title: str
    description: str
    status: ScenarioStatus
    latest_version_number: int | None
    latest_published_at: datetime | None


class ScenarioCatalogResponse(BaseModel):
    scenarios: list[ScenarioSummaryResponse]
    permissions: list[Permission]

    @classmethod
    def from_result(cls, result: ScenarioCatalog) -> Self:
        return cls(
            scenarios=[
                ScenarioSummaryResponse(
                    id=item.scenario.id,
                    title=item.scenario.title,
                    description=item.scenario.description,
                    status=item.status,
                    latest_version_number=item.latest_version_number,
                    latest_published_at=item.latest_published_at,
                )
                for item in result.scenarios
            ],
            permissions=sorted(result.permissions),
        )


class DraftResponse(BaseModel):
    revision: int
    title: str
    description: str
    public_brief: PublicBriefSchema
    persona: PersonaSchema
    persona_source_id: UUID | None
    difficulty: DifficultySchema
    facts: list[FactSchema]
    dependencies: list[DependencySchema]
    objections: list[ObjectionSchema]
    validation_issues: list[str]
    updated_by: UUID
    updated_at: datetime
    generation: GenerationMetadataSchema | None = None

    @classmethod
    def from_domain(cls, value: ScenarioDraft) -> Self:
        return cls(
            revision=value.revision,
            title=value.title,
            description=value.description,
            public_brief=PublicBriefSchema.from_domain(value.public_brief),
            persona=PersonaSchema.from_domain(value.persona),
            persona_source_id=value.persona_source_id,
            difficulty=DifficultySchema.from_domain(value.difficulty),
            facts=[FactSchema.from_domain(item) for item in value.facts],
            dependencies=[
                DependencySchema.model_validate(item, from_attributes=True)
                for item in value.dependencies
            ],
            objections=[ObjectionSchema.from_domain(item) for item in value.objections],
            validation_issues=list(value.validation_issues),
            updated_by=value.updated_by,
            updated_at=value.updated_at,
            generation=GenerationMetadataSchema.model_validate(value.generation)
            if value.generation
            else None,
        )


class VersionSummaryResponse(BaseModel):
    id: UUID
    number: int
    content_hash: str
    published_by: UUID
    published_at: datetime

    @classmethod
    def from_domain(cls, value: ScenarioVersionSummary) -> Self:
        return cls.model_validate(value, from_attributes=True)


class ScenarioBuilderResponse(BaseModel):
    id: UUID
    status: ScenarioStatus
    archived_at: datetime | None
    draft: DraftResponse
    versions: list[VersionSummaryResponse]
    permissions: list[Permission]

    @classmethod
    def from_result(cls, result: ScenarioBuilderDetail) -> Self:
        status = (
            ScenarioStatus.ARCHIVED
            if result.scenario.archived_at is not None
            else ScenarioStatus.PUBLISHED
            if result.versions
            else ScenarioStatus.DRAFT
        )
        return cls(
            id=result.scenario.id,
            status=status,
            archived_at=result.scenario.archived_at,
            draft=DraftResponse.from_domain(result.draft),
            versions=[VersionSummaryResponse.from_domain(item) for item in result.versions],
            permissions=sorted(result.permissions),
        )


class PublishedVersionResponse(BaseModel):
    id: UUID
    number: int
    content_hash: str
    published_at: datetime

    @classmethod
    def from_domain(cls, value: ScenarioVersion) -> Self:
        return cls(
            id=value.id,
            number=value.number,
            content_hash=value.content_hash,
            published_at=value.published_at,
        )
