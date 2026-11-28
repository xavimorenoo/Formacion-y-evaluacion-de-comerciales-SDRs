"""Sealed scenario aggregate and publication invariants."""

import hashlib
import json
from dataclasses import asdict, dataclass, field, replace
from datetime import UTC, datetime
from enum import StrEnum
from types import MappingProxyType
from typing import TYPE_CHECKING, Any
from urllib.parse import urlparse
from uuid import UUID, uuid4

from app.prospects.domain.models import PersonaProfile, ResponseStyle
from app.scenarios.domain.conditions import (
    AlwaysCondition,
    Condition,
    condition_to_data,
    validate_condition_references,
)
from app.shared.errors import InvalidInput

SCENARIO_SCHEMA_VERSION = 1

if TYPE_CHECKING:
    from app.scenarios.domain.generation import GenerationMetadata


class SpinLayer(StrEnum):
    SITUATION = "SITUATION"
    PROBLEM = "PROBLEM"
    IMPLICATION = "IMPLICATION"
    NEED_PAYOFF = "NEED_PAYOFF"


class AllowedDisclosure(StrEnum):
    PUBLIC = "PUBLIC"
    ANSWER_WHEN_ELIGIBLE = "ANSWER_WHEN_ELIGIBLE"
    MAY_VOLUNTEER_WHEN_ELIGIBLE = "MAY_VOLUNTEER_WHEN_ELIGIBLE"
    NEVER_DURING_CALL = "NEVER_DURING_CALL"


class RequiredProvenance(StrEnum):
    DISCOVERED = "DISCOVERED"
    REVEALED = "REVEALED"


class DifficultyPreset(StrEnum):
    EASY = "EASY"
    MEDIUM = "MEDIUM"
    HARD = "HARD"
    CUSTOM = "CUSTOM"


class ScenarioStatus(StrEnum):
    DRAFT = "DRAFT"
    PUBLISHED = "PUBLISHED"
    ARCHIVED = "ARCHIVED"


def _text(value: str, label: str, maximum: int) -> None:
    if value != value.strip() or not value or len(value) > maximum:
        raise InvalidInput(
            f"{label} debe estar informado y tener como máximo {maximum} caracteres."
        )


def _score(value: int, label: str) -> None:
    if not 0 <= value <= 100:
        raise InvalidInput(f"{label} debe estar entre 0 y 100.")


def _aware(value: datetime, label: str) -> None:
    if value.tzinfo is None or value.utcoffset() is None:
        raise InvalidInput(f"{label} debe incluir zona horaria.")


@dataclass(frozen=True, slots=True)
class PublicInformation:
    key: str
    statement: str
    source_url: str | None = None

    def __post_init__(self) -> None:
        _text(self.key, "La clave de información pública", 80)
        if not self.key.replace("_", "").isalnum():
            raise InvalidInput("La clave de información pública no es válida.")
        _text(self.statement, "La información pública", 1000)
        if self.source_url is not None:
            _web_url(self.source_url, "La fuente pública")


@dataclass(frozen=True, slots=True)
class PublicBrief:
    company_name: str
    sector: str
    prospect_name: str
    prospect_role: str
    description: str
    offered_product: str
    website: str | None = None
    employee_count: int | None = None
    country: str | None = None
    public_information: tuple[PublicInformation, ...] = ()
    context: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        for value, label, maximum in (
            (self.company_name, "La empresa", 160),
            (self.sector, "El sector", 120),
            (self.prospect_name, "El prospecto", 160),
            (self.prospect_role, "El cargo", 160),
            (self.description, "La descripción", 2000),
            (self.offered_product, "El producto ofrecido", 500),
        ):
            _text(value, label, maximum)
        if self.website is not None:
            _web_url(self.website, "La web")
        if self.employee_count is not None and self.employee_count < 1:
            raise InvalidInput("El número de empleados debe ser positivo.")
        if self.country is not None:
            _text(self.country, "El país", 100)
        keys = [item.key for item in self.public_information]
        if len(keys) != len(set(keys)):
            raise InvalidInput("Las claves de información pública deben ser únicas.")
        if len(self.public_information) > 50 or len(self.context) > 50:
            raise InvalidInput("El brief público supera el número de elementos permitido.")
        for item in self.context:
            _text(item, "El contexto", 1000)


def _web_url(value: str, label: str) -> None:
    parsed = urlparse(value)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc or len(value) > 2048:
        raise InvalidInput(f"{label} debe ser una URL HTTP(S) válida.")


@dataclass(frozen=True, slots=True)
class DifficultySettings:
    preset: DifficultyPreset
    public_information_level: int
    initial_patience: int
    time_limit_seconds: int | None
    resistance: int
    required_discovery_depth: int
    maximum_objections: int
    unlock_threshold: int
    maximum_noise_facts: int
    minimum_unlockable_facts: int

    def __post_init__(self) -> None:
        for value, label in (
            (self.public_information_level, "El nivel de información pública"),
            (self.initial_patience, "La paciencia efectiva"),
            (self.resistance, "La resistencia efectiva"),
            (self.unlock_threshold, "El umbral de desbloqueo"),
        ):
            _score(value, label)
        if self.time_limit_seconds is not None and self.time_limit_seconds not in {180, 300, 600}:
            raise InvalidInput("El tiempo debe ser 3, 5 o 10 minutos, o ilimitado.")
        if not 1 <= self.required_discovery_depth <= 20:
            raise InvalidInput("La profundidad requerida debe estar entre 1 y 20.")
        if not 0 <= self.maximum_objections <= 20:
            raise InvalidInput("El número de objeciones debe estar entre 0 y 20.")
        if not 0 <= self.maximum_noise_facts <= 50:
            raise InvalidInput("El número de facts de ruido debe estar entre 0 y 50.")
        if not 1 <= self.minimum_unlockable_facts <= 100:
            raise InvalidInput("Los facts desbloqueables requeridos deben estar entre 1 y 100.")

    @classmethod
    def from_preset(cls, preset: DifficultyPreset) -> "DifficultySettings":
        values = {
            DifficultyPreset.EASY: (80, 80, None, 25, 1, 1, 35, 1, 1),
            DifficultyPreset.MEDIUM: (55, 60, 600, 50, 2, 2, 55, 3, 2),
            DifficultyPreset.HARD: (30, 40, 300, 80, 3, 4, 70, 6, 3),
        }
        if preset is DifficultyPreset.CUSTOM:
            raise InvalidInput("La dificultad personalizada requiere parámetros explícitos.")
        return cls(preset, *values[preset])


@dataclass(frozen=True, slots=True)
class ScenarioFact:
    id: UUID
    key: str
    name: str
    description: str
    spin_layer: SpinLayer
    weight: int
    category: str
    is_noise: bool
    is_public: bool
    unlock_condition: Condition
    allowed_disclosure: AllowedDisclosure
    contradicts_public_fact_key: str | None = None

    def __post_init__(self) -> None:
        _text(self.key, "La clave del fact", 80)
        if not self.key.replace("_", "").isalnum():
            raise InvalidInput("La clave del fact no es válida.")
        _text(self.name, "El nombre del fact", 160)
        _text(self.description, "La descripción del fact", 2000)
        _text(self.category, "La categoría del fact", 80)
        if not 0 <= self.weight <= 100:
            raise InvalidInput("El peso del fact debe estar entre 0 y 100.")
        if self.is_noise and self.weight != 0:
            raise InvalidInput("Un fact de ruido no puede aportar puntuación.")
        if self.is_public and (
            self.weight != 0
            or self.allowed_disclosure is not AllowedDisclosure.PUBLIC
            or not isinstance(self.unlock_condition, AlwaysCondition)
        ):
            raise InvalidInput("Un fact público debe ser visible siempre y no aportar puntuación.")
        if not self.is_public and self.allowed_disclosure is AllowedDisclosure.PUBLIC:
            raise InvalidInput("Un fact privado no puede declararse como público.")
        if not self.is_noise and not self.is_public and self.weight == 0:
            raise InvalidInput("Un fact puntuable privado debe tener peso positivo.")


@dataclass(frozen=True, slots=True)
class FactDependency:
    fact_key: str
    prerequisite_fact_key: str
    required_provenance: RequiredProvenance

    def __post_init__(self) -> None:
        if self.fact_key == self.prerequisite_fact_key:
            raise InvalidInput("Un fact no puede depender de sí mismo.")


@dataclass(frozen=True, slots=True)
class ScenarioObjection:
    id: UUID
    code: str
    statement: str
    trigger_condition: Condition
    resolution_condition: Condition
    allowed_responses: tuple[str, ...]
    priority: int

    def __post_init__(self) -> None:
        _text(self.code, "El código de objeción", 80)
        if not self.code.replace("_", "").isalnum():
            raise InvalidInput("El código de objeción no es válido.")
        _text(self.statement, "La objeción", 1000)
        if not 1 <= len(self.allowed_responses) <= 20:
            raise InvalidInput("Una objeción requiere entre una y veinte respuestas permitidas.")
        for response in self.allowed_responses:
            _text(response, "La respuesta permitida", 1000)
        if len(set(self.allowed_responses)) != len(self.allowed_responses):
            raise InvalidInput("Las respuestas permitidas no pueden repetirse.")
        if not 0 <= self.priority <= 100:
            raise InvalidInput("La prioridad de la objeción debe estar entre 0 y 100.")


@dataclass(frozen=True, slots=True)
class Scenario:
    id: UUID
    organization_id: UUID
    title: str
    description: str
    created_by: UUID
    created_at: datetime
    archived_at: datetime | None = None

    def __post_init__(self) -> None:
        _text(self.title, "El título del escenario", 160)
        _text(self.description, "La descripción del escenario", 2000)
        _aware(self.created_at, "La fecha de creación")
        if self.archived_at is not None:
            _aware(self.archived_at, "La fecha de archivo")

    def archive(self, at: datetime) -> "Scenario":
        _aware(at, "La fecha de archivo")
        return replace(self, archived_at=at)

    def restore(self) -> "Scenario":
        return replace(self, archived_at=None)


@dataclass(frozen=True, slots=True)
class ScenarioDraft:
    """Editable snapshot. Cross-reference invariants are enforced only when publishing."""

    scenario_id: UUID
    organization_id: UUID
    title: str
    description: str
    public_brief: PublicBrief
    persona: PersonaProfile
    persona_source_id: UUID | None
    difficulty: DifficultySettings
    facts: tuple[ScenarioFact, ...]
    dependencies: tuple[FactDependency, ...]
    objections: tuple[ScenarioObjection, ...]
    revision: int
    updated_by: UUID
    updated_at: datetime
    generation: "GenerationMetadata | None" = None

    def __post_init__(self) -> None:
        _text(self.title, "El título del escenario", 160)
        _text(self.description, "La descripción del escenario", 2000)
        if self.revision < 1:
            raise InvalidInput("La revisión del borrador debe ser positiva.")
        _aware(self.updated_at, "La fecha de actualización")

    @property
    def validation_issues(self) -> tuple[str, ...]:
        try:
            self.to_version(1, self.updated_by, self.updated_at)
        except InvalidInput as error:
            return (str(error),)
        return ()

    def to_version(
        self,
        number: int,
        published_by: UUID,
        published_at: datetime,
    ) -> "ScenarioVersion":
        if self.generation is not None:
            from app.scenarios.domain.generation import generated_issues

            issues = generated_issues(self)
            if issues:
                raise InvalidInput(" ".join(issues))
        return ScenarioVersion(
            id=uuid4(),
            organization_id=self.organization_id,
            scenario_id=self.scenario_id,
            number=number,
            public_brief=self.public_brief,
            persona=self.persona,
            persona_source_id=self.persona_source_id,
            difficulty=self.difficulty,
            facts=self.facts,
            dependencies=self.dependencies,
            objections=self.objections,
            published_by=published_by,
            published_at=published_at,
        )


@dataclass(frozen=True, slots=True)
class ScenarioOverview:
    scenario: Scenario
    latest_version_number: int | None
    latest_published_at: datetime | None

    @property
    def status(self) -> ScenarioStatus:
        if self.scenario.archived_at is not None:
            return ScenarioStatus.ARCHIVED
        if self.latest_version_number is not None:
            return ScenarioStatus.PUBLISHED
        return ScenarioStatus.DRAFT


@dataclass(frozen=True, slots=True)
class ScenarioVersionSummary:
    id: UUID
    number: int
    content_hash: str
    published_by: UUID
    published_at: datetime

    def __post_init__(self) -> None:
        if self.number < 1:
            raise InvalidInput("La versión del escenario debe ser positiva.")
        if len(self.content_hash) != 64:
            raise InvalidInput("La huella de la versión no es válida.")
        _aware(self.published_at, "La fecha de publicación")


def starter_draft(scenario: Scenario, actor: UUID, at: datetime) -> ScenarioDraft:
    """Creates a publishable baseline without inventing customer-specific facts."""

    return ScenarioDraft(
        scenario_id=scenario.id,
        organization_id=scenario.organization_id,
        title=scenario.title,
        description=scenario.description,
        public_brief=PublicBrief(
            company_name="Empresa por definir",
            sector="Sector por definir",
            prospect_name="Prospecto por definir",
            prospect_role="Responsable por definir",
            description=scenario.description,
            offered_product="Producto por definir",
        ),
        persona=PersonaProfile(
            name="Prospecto por definir",
            personality="Profesional, prudente y dispuesto a responder preguntas relevantes.",
            response_style=ResponseStyle.CONVERSATIONAL,
            initial_patience=60,
            skepticism=50,
            verbosity=50,
            pitch_sensitivity=50,
            interruption_tolerance=50,
            technical_level=50,
            economic_focus=50,
            resistance=50,
        ),
        persona_source_id=None,
        difficulty=DifficultySettings.from_preset(DifficultyPreset.EASY),
        facts=(
            ScenarioFact(
                id=uuid4(),
                key="need_to_discover",
                name="Necesidad por descubrir",
                description="Sustituye este fact por una necesidad verificable del prospecto.",
                spin_layer=SpinLayer.PROBLEM,
                weight=100,
                category="necesidad",
                is_noise=False,
                is_public=False,
                unlock_condition=AlwaysCondition(),
                allowed_disclosure=AllowedDisclosure.ANSWER_WHEN_ELIGIBLE,
            ),
        ),
        dependencies=(),
        objections=(),
        revision=1,
        updated_by=actor,
        updated_at=at,
    )


@dataclass(frozen=True, slots=True)
class ScenarioVersion:
    id: UUID
    organization_id: UUID
    scenario_id: UUID
    number: int
    public_brief: PublicBrief
    persona: PersonaProfile
    persona_source_id: UUID | None
    difficulty: DifficultySettings
    facts: tuple[ScenarioFact, ...]
    dependencies: tuple[FactDependency, ...]
    objections: tuple[ScenarioObjection, ...]
    published_by: UUID
    published_at: datetime
    schema_version: int = SCENARIO_SCHEMA_VERSION
    content_hash: str = field(init=False)

    def __post_init__(self) -> None:
        if self.number < 1:
            raise InvalidInput("La versión del escenario debe ser positiva.")
        if self.schema_version != SCENARIO_SCHEMA_VERSION:
            raise InvalidInput("La versión del esquema de escenario no está soportada.")
        _aware(self.published_at, "La fecha de publicación")
        object.__setattr__(self, "facts", tuple(sorted(self.facts, key=lambda item: item.key)))
        object.__setattr__(
            self,
            "dependencies",
            tuple(
                sorted(
                    self.dependencies,
                    key=lambda item: (item.fact_key, item.prerequisite_fact_key),
                )
            ),
        )
        object.__setattr__(
            self,
            "objections",
            tuple(sorted(self.objections, key=lambda item: item.code)),
        )
        self._validate_content()
        object.__setattr__(self, "content_hash", _content_hash(self))

    def _validate_content(self) -> None:
        if not self.facts:
            raise InvalidInput("Una versión necesita facts.")
        fact_keys = [fact.key for fact in self.facts]
        fact_ids = [fact.id for fact in self.facts]
        objection_codes = [objection.code for objection in self.objections]
        objection_ids = [objection.id for objection in self.objections]
        if len(fact_keys) != len(set(fact_keys)) or len(fact_ids) != len(set(fact_ids)):
            raise InvalidInput("Los facts deben tener claves e identificadores únicos.")
        if len(objection_codes) != len(set(objection_codes)) or len(objection_ids) != len(
            set(objection_ids)
        ):
            raise InvalidInput("Las objeciones deben tener códigos e identificadores únicos.")
        if not any(not fact.is_noise and not fact.is_public for fact in self.facts):
            raise InvalidInput("Una versión necesita al menos un fact privado puntuable.")
        keys = frozenset(fact_keys)
        codes = frozenset(objection_codes)
        facts_by_key = MappingProxyType({fact.key: fact for fact in self.facts})
        for fact in self.facts:
            validate_condition_references(
                fact.unlock_condition, fact_keys=keys, objection_codes=codes
            )
            target = fact.contradicts_public_fact_key
            if target is not None and (
                fact.is_public or target not in facts_by_key or not facts_by_key[target].is_public
            ):
                raise InvalidInput(
                    "Una contradicción debe partir de un fact privado y apuntar a uno público."
                )
        for objection in self.objections:
            validate_condition_references(
                objection.trigger_condition,
                fact_keys=keys,
                objection_codes=codes,
                current_objection=objection.code,
            )
            validate_condition_references(
                objection.resolution_condition,
                fact_keys=keys,
                objection_codes=codes,
                current_objection=objection.code,
            )
        edges: dict[str, set[str]] = {key: set() for key in keys}
        seen_dependencies: set[tuple[str, str]] = set()
        for dependency in self.dependencies:
            pair = (dependency.fact_key, dependency.prerequisite_fact_key)
            if pair in seen_dependencies:
                raise InvalidInput("Las dependencias entre facts no pueden repetirse.")
            seen_dependencies.add(pair)
            if dependency.fact_key not in keys or dependency.prerequisite_fact_key not in keys:
                raise InvalidInput("Una dependencia referencia un fact inexistente.")
            edges[dependency.fact_key].add(dependency.prerequisite_fact_key)
        depths = _dependency_depths(edges)
        if max(depths.values(), default=0) < self.difficulty.required_discovery_depth:
            raise InvalidInput("El grafo no alcanza la profundidad exigida por la dificultad.")
        if sum(fact.is_noise for fact in self.facts) > self.difficulty.maximum_noise_facts:
            raise InvalidInput("La versión supera el ruido permitido por la dificultad.")
        unlockable = sum(
            not fact.is_public
            and fact.allowed_disclosure is not AllowedDisclosure.NEVER_DURING_CALL
            for fact in self.facts
        )
        if unlockable < self.difficulty.minimum_unlockable_facts:
            raise InvalidInput("La versión no ofrece suficientes facts desbloqueables.")
        if len(self.objections) > self.difficulty.maximum_objections:
            raise InvalidInput("La versión supera las objeciones permitidas por la dificultad.")


def _dependency_depths(edges: dict[str, set[str]]) -> dict[str, int]:
    visiting: set[str] = set()
    depths: dict[str, int] = {}

    def visit(key: str) -> int:
        if key in visiting:
            raise InvalidInput("El grafo de facts contiene un ciclo.")
        if key in depths:
            return depths[key]
        visiting.add(key)
        depth = 1 + max((visit(parent) for parent in edges[key]), default=0)
        visiting.remove(key)
        depths[key] = depth
        return depth

    for key in edges:
        visit(key)
    return depths


def _content_hash(version: ScenarioVersion) -> str:
    content: dict[str, Any] = {
        "schema_version": version.schema_version,
        "scenario_id": str(version.scenario_id),
        "number": version.number,
        "public_brief": asdict(version.public_brief),
        "persona": asdict(version.persona),
        "persona_source_id": str(version.persona_source_id) if version.persona_source_id else None,
        "difficulty": asdict(version.difficulty),
        "facts": [
            {
                **asdict(fact),
                "id": str(fact.id),
                "spin_layer": fact.spin_layer.value,
                "allowed_disclosure": fact.allowed_disclosure.value,
                "unlock_condition": condition_to_data(fact.unlock_condition),
            }
            for fact in version.facts
        ],
        "dependencies": [
            {
                "fact_key": item.fact_key,
                "prerequisite_fact_key": item.prerequisite_fact_key,
                "required_provenance": item.required_provenance.value,
            }
            for item in version.dependencies
        ],
        "objections": [
            {
                **asdict(item),
                "id": str(item.id),
                "trigger_condition": condition_to_data(item.trigger_condition),
                "resolution_condition": condition_to_data(item.resolution_condition),
            }
            for item in version.objections
        ],
    }
    canonical = json.dumps(content, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode()).hexdigest()


def utc_now() -> datetime:
    return datetime.now(UTC)
