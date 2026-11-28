"""A small, typed condition language. Conditions are data, never executable code."""

from dataclasses import dataclass
from enum import StrEnum
from typing import cast

from app.shared.errors import InvalidInput

MAX_CONDITION_DEPTH = 6
MAX_CONDITION_NODES = 50


class ProspectMetric(StrEnum):
    INTEREST = "interest"
    TRUST = "trust"
    PATIENCE = "patience"
    IRRITATION = "irritation"
    ENGAGEMENT = "engagement"


class ComparisonOperator(StrEnum):
    AT_LEAST = "at_least"
    AT_MOST = "at_most"


class FactKnowledge(StrEnum):
    DISCOVERED = "discovered"
    REVEALED = "revealed"


@dataclass(frozen=True, slots=True)
class AlwaysCondition:
    pass


@dataclass(frozen=True, slots=True)
class StateCondition:
    metric: ProspectMetric
    operator: ComparisonOperator
    value: int

    def __post_init__(self) -> None:
        if not 0 <= self.value <= 100:
            raise InvalidInput("El umbral de estado debe estar entre 0 y 100.")


@dataclass(frozen=True, slots=True)
class FactCondition:
    fact_key: str
    knowledge: FactKnowledge

    def __post_init__(self) -> None:
        _require_key(self.fact_key, "fact")


@dataclass(frozen=True, slots=True)
class ObjectionResolvedCondition:
    objection_code: str

    def __post_init__(self) -> None:
        _require_key(self.objection_code, "objeción")


@dataclass(frozen=True, slots=True)
class RelevantQuestionCondition:
    fact_key: str

    def __post_init__(self) -> None:
        _require_key(self.fact_key, "fact")


@dataclass(frozen=True, slots=True)
class ErrorAbsentCondition:
    error_code: str

    def __post_init__(self) -> None:
        _require_key(self.error_code, "error")


@dataclass(frozen=True, slots=True)
class AllCondition:
    conditions: tuple["Condition", ...]

    def __post_init__(self) -> None:
        _validate_group(self.conditions)


@dataclass(frozen=True, slots=True)
class AnyCondition:
    conditions: tuple["Condition", ...]

    def __post_init__(self) -> None:
        _validate_group(self.conditions)


type Condition = (
    AlwaysCondition
    | StateCondition
    | FactCondition
    | ObjectionResolvedCondition
    | RelevantQuestionCondition
    | ErrorAbsentCondition
    | AllCondition
    | AnyCondition
)


def _require_key(value: str, label: str) -> None:
    if not value or len(value) > 80 or not value.replace("_", "").isalnum():
        raise InvalidInput(f"La clave de {label} no es válida.")


def _validate_group(conditions: tuple[Condition, ...]) -> None:
    if len(conditions) < 2:
        raise InvalidInput("Los grupos de condiciones requieren al menos dos elementos.")
    depth = 1 + max(condition_shape(item)[0] for item in conditions)
    nodes = 1 + sum(condition_shape(item)[1] for item in conditions)
    if depth > MAX_CONDITION_DEPTH or nodes > MAX_CONDITION_NODES:
        raise InvalidInput("El árbol de condiciones supera los límites permitidos.")


def condition_shape(condition: Condition) -> tuple[int, int]:
    if isinstance(condition, (AllCondition, AnyCondition)):
        shapes = [condition_shape(item) for item in condition.conditions]
        return 1 + max(depth for depth, _ in shapes), 1 + sum(nodes for _, nodes in shapes)
    return 1, 1


def validate_condition_references(
    condition: Condition,
    *,
    fact_keys: frozenset[str],
    objection_codes: frozenset[str],
    current_objection: str | None = None,
) -> None:
    if isinstance(condition, (AllCondition, AnyCondition)):
        for child in condition.conditions:
            validate_condition_references(
                child,
                fact_keys=fact_keys,
                objection_codes=objection_codes,
                current_objection=current_objection,
            )
    elif isinstance(condition, (FactCondition, RelevantQuestionCondition)):
        if condition.fact_key not in fact_keys:
            raise InvalidInput(f"La condición referencia el fact inexistente {condition.fact_key}.")
    elif isinstance(condition, ObjectionResolvedCondition):
        if condition.objection_code not in objection_codes:
            raise InvalidInput(
                f"La condición referencia la objeción inexistente {condition.objection_code}."
            )
        if condition.objection_code == current_objection:
            raise InvalidInput("Una objeción no puede resolverse a sí misma como condición.")


def condition_to_data(condition: Condition) -> dict[str, object]:
    if isinstance(condition, AlwaysCondition):
        return {"type": "always"}
    if isinstance(condition, StateCondition):
        return {
            "type": "state",
            "metric": condition.metric.value,
            "operator": condition.operator.value,
            "value": condition.value,
        }
    if isinstance(condition, FactCondition):
        return {
            "type": "fact",
            "fact_key": condition.fact_key,
            "knowledge": condition.knowledge.value,
        }
    if isinstance(condition, ObjectionResolvedCondition):
        return {"type": "objection_resolved", "objection_code": condition.objection_code}
    if isinstance(condition, RelevantQuestionCondition):
        return {"type": "relevant_question", "fact_key": condition.fact_key}
    if isinstance(condition, ErrorAbsentCondition):
        return {"type": "error_absent", "error_code": condition.error_code}
    return {
        "type": "all" if isinstance(condition, AllCondition) else "any",
        "conditions": [condition_to_data(item) for item in condition.conditions],
    }


def condition_from_data(data: object) -> Condition:
    if not isinstance(data, dict) or not isinstance(data.get("type"), str):
        raise InvalidInput("La condición persistida no tiene un formato válido.")
    kind = data["type"]
    try:
        if kind == "always":
            return AlwaysCondition()
        if kind == "state":
            return StateCondition(
                ProspectMetric(str(data["metric"])),
                ComparisonOperator(str(data["operator"])),
                int(cast(int, data["value"])),
            )
        if kind == "fact":
            return FactCondition(str(data["fact_key"]), FactKnowledge(str(data["knowledge"])))
        if kind == "objection_resolved":
            return ObjectionResolvedCondition(str(data["objection_code"]))
        if kind == "relevant_question":
            return RelevantQuestionCondition(str(data["fact_key"]))
        if kind == "error_absent":
            return ErrorAbsentCondition(str(data["error_code"]))
        if kind in {"all", "any"}:
            raw_children = data["conditions"]
            if not isinstance(raw_children, list):
                raise InvalidInput("El grupo de condiciones persistido no es una lista.")
            children = tuple(condition_from_data(item) for item in raw_children)
            return AllCondition(children) if kind == "all" else AnyCondition(children)
    except (KeyError, TypeError, ValueError) as error:
        raise InvalidInput("La condición persistida no tiene un formato válido.") from error
    raise InvalidInput("El tipo de condición persistida no está permitido.")
