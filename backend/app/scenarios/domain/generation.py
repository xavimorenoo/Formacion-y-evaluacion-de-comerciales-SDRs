"""Editorial provenance and structural quality checks for generated drafts."""

from dataclasses import dataclass
from typing import Literal

from app.scenarios.domain.conditions import (
    AllCondition,
    AlwaysCondition,
    AnyCondition,
    ComparisonOperator,
    Condition,
    ErrorAbsentCondition,
    FactCondition,
    FactKnowledge,
    ObjectionResolvedCondition,
    RelevantQuestionCondition,
    StateCondition,
)
from app.scenarios.domain.models import (
    AllowedDisclosure,
    RequiredProvenance,
    ScenarioDraft,
    SpinLayer,
)
from app.shared.errors import InvalidInput

type GeneratedOutcome = Literal["MEETING_BOOKED", "QUALIFIED_MEETING_BOOKED", "LOST", "INCOMPLETE"]


@dataclass(frozen=True, slots=True)
class OutcomeGuide:
    outcome: GeneratedOutcome
    explanation: str

    def __post_init__(self) -> None:
        if self.outcome not in {"MEETING_BOOKED", "QUALIFIED_MEETING_BOOKED", "LOST", "INCOMPLETE"}:
            raise InvalidInput("El desenlace no pertenece al motor de simulación.")
        if not 20 <= len(self.explanation.strip()) <= 500:
            raise InvalidInput("Explica cada desenlace en entre 20 y 500 caracteres.")


@dataclass(frozen=True, slots=True)
class GenerationMetadata:
    provider: str
    model: str
    prompt_version: int
    prompt_hash: str
    outcomes: tuple[OutcomeGuide, ...]
    review_notes: tuple[str, ...]

    def __post_init__(self) -> None:
        if (
            not self.provider
            or not self.model
            or self.prompt_version < 1
            or len(self.prompt_hash) != 64
        ):
            raise InvalidInput("La procedencia de generación no es válida.")
        codes = [item.outcome for item in self.outcomes]
        if not 2 <= len(codes) <= 4 or len(set(codes)) != len(codes):
            raise InvalidInput("Los desenlaces deben ser distintos.")
        if not {"QUALIFIED_MEETING_BOOKED", "LOST"} <= set(codes):
            raise InvalidInput("Incluye una reunión cualificada y una llamada perdida.")
        if not 1 <= len(self.review_notes) <= 5 or any(
            not 10 <= len(note.strip()) <= 500 for note in self.review_notes
        ):
            raise InvalidInput("La propuesta necesita notas de revisión acotadas.")


def generated_issues(draft: ScenarioDraft) -> tuple[str, ...]:
    """Conservative reachability; this does not certify natural-language truth."""
    issues: list[str] = []
    scoring = [fact for fact in draft.facts if not fact.is_public and not fact.is_noise]
    weights = {
        layer: sum(f.weight for f in scoring if f.spin_layer is layer) for layer in SpinLayer
    }
    total = sum(weights.values())
    if not total or any(not 0.10 <= weight / total <= 0.40 for weight in weights.values()):
        issues.append("Cada capa SPIN debe aportar entre el 10 % y el 40 % del peso privado.")
    if not draft.objections:
        issues.append("Añade al menos una objeción con respuesta y resolución.")
    if draft.persona.name != draft.public_brief.prospect_name:
        issues.append("El nombre del prospecto debe coincidir con su persona.")
    descriptions = [f.description.casefold().strip() for f in scoring]
    if len(set(descriptions)) != len(descriptions):
        issues.append("Los hechos privados deben aportar información distinta.")
    public_text = " ".join(
        (
            draft.title,
            draft.description,
            draft.public_brief.description,
            draft.public_brief.offered_product,
            *draft.public_brief.context,
            *(item.statement for item in draft.public_brief.public_information),
        )
    ).casefold()
    if any(text in public_text for text in descriptions):
        issues.append("El brief público no puede copiar hechos privados puntuables.")
    revealed = {fact.key for fact in draft.facts if fact.is_public}
    discovered: set[str] = set()
    resolved: set[str] = set()
    try:
        for _ in range(len(draft.facts) + len(draft.objections) + 1):
            before = (len(discovered), len(resolved))
            for fact in draft.facts:
                if fact.is_public or fact.allowed_disclosure is AllowedDisclosure.NEVER_DURING_CALL:
                    continue
                prerequisites = [item for item in draft.dependencies if item.fact_key == fact.key]
                if all(
                    item.prerequisite_fact_key
                    in (
                        discovered
                        if item.required_provenance is RequiredProvenance.DISCOVERED
                        else revealed
                    )
                    for item in prerequisites
                ) and _options(fact.unlock_condition, discovered, revealed, resolved):
                    discovered.add(fact.key)
                    revealed.add(fact.key)
            for objection in draft.objections:
                if _options(
                    objection.trigger_condition, discovered, revealed, resolved
                ) and _options(objection.resolution_condition, discovered, revealed, resolved):
                    resolved.add(objection.code)
            if before == (len(discovered), len(resolved)):
                break
        if any(fact.key not in discovered for fact in scoring):
            issues.append("Hay hechos puntuables con dependencias o condiciones imposibles.")
        if any(item.code not in resolved for item in draft.objections):
            issues.append("Hay objeciones sin una resolución alcanzable.")
    except InvalidInput as error:
        issues.append(str(error))
    return tuple(issues)


type Bounds = dict[str, tuple[int, int]]


def _options(
    condition: Condition, discovered: set[str], revealed: set[str], resolved: set[str]
) -> list[Bounds]:
    if isinstance(condition, (AlwaysCondition, RelevantQuestionCondition, ErrorAbsentCondition)):
        return [{}]
    if isinstance(condition, FactCondition):
        known = discovered if condition.knowledge is FactKnowledge.DISCOVERED else revealed
        return [{}] if condition.fact_key in known else []
    if isinstance(condition, ObjectionResolvedCondition):
        return [{}] if condition.objection_code in resolved else []
    if isinstance(condition, StateCondition):
        interval = (
            (condition.value, 100)
            if condition.operator is ComparisonOperator.AT_LEAST
            else (0, condition.value)
        )
        return [{condition.metric.value: interval}]
    alternatives: list[Bounds] = [{}] if isinstance(condition, AllCondition) else []
    for child in condition.conditions:
        choices = _options(child, discovered, revealed, resolved)
        if isinstance(condition, AnyCondition):
            alternatives.extend(choices)
        else:
            merged: list[Bounds] = []
            for current in alternatives:
                for choice in choices:
                    combined = dict(current)
                    for metric, (low, high) in choice.items():
                        previous = combined.get(metric, (0, 100))
                        combined[metric] = (max(low, previous[0]), min(high, previous[1]))
                    if all(low <= high for low, high in combined.values()):
                        merged.append(combined)
            alternatives = merged
        if len(alternatives) > 64:
            raise InvalidInput("Simplifica las condiciones para validar su alcance con seguridad.")
    return alternatives
