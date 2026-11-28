"""Explain unfulfilled conditions at closure; distinguish historical availability."""

from app.scenarios.domain.conditions import (
    AllCondition,
    AlwaysCondition,
    AnyCondition,
    Condition,
    ErrorAbsentCondition,
    FactCondition,
    ObjectionResolvedCondition,
    RelevantQuestionCondition,
    StateCondition,
)
from app.scenarios.domain.models import RequiredProvenance, ScenarioFact, ScenarioVersion, SpinLayer
from app.simulations.domain.engine import condition_matches
from app.simulations.domain.models import (
    FactProvenance,
    ProspectState,
    QuestionKind,
    TurnObservation,
)

from .models import MissedOpportunity


def missed_opportunity(
    fact: ScenarioFact,
    version: ScenarioVersion,
    state: ProspectState,
    available: bool,
) -> MissedOpportunity:
    observation = TurnObservation(QuestionKind.OPEN, (fact.key,))
    known = {item.key: item.provenance for item in state.known_facts}
    missing: list[str] = []
    if not available:
        if state.trust < version.difficulty.unlock_threshold:
            missing.append(f"Confianza mínima {version.difficulty.unlock_threshold} al cierre.")
        for dependency in version.dependencies:
            if dependency.fact_key == fact.key and (
                dependency.prerequisite_fact_key not in known
                or (
                    dependency.required_provenance is RequiredProvenance.DISCOVERED
                    and known[dependency.prerequisite_fact_key]
                    is not FactProvenance.DISCOVERED_BY_QUESTION
                )
            ):
                missing.append(
                    f"Prerequisito {dependency.prerequisite_fact_key}: "
                    f"{dependency.required_provenance.value}."
                )
        missing.extend(_missing(fact.unlock_condition, state, observation))
    if not missing:
        missing.append("No hubo una respuesta confirmada que revelara este hecho.")
    approach = {
        SpinLayer.SITUATION: "Verificar el contexto con una pregunta abierta sobre este tema.",
        SpinLayer.PROBLEM: "Explorar dificultades concretas del tema sin sugerir el problema.",
        SpinLayer.IMPLICATION: "Profundizar en las consecuencias del problema ya expresado.",
        SpinLayer.NEED_PAYOFF: "Explorar qué valor tendría resolver el problema reconocido.",
    }[fact.spin_layer]
    return MissedOpportunity(
        fact.key,
        fact.name,
        fact.description,
        fact.spin_layer,
        fact.weight,
        available,
        tuple(missing),
        f"Aporta {fact.weight} de peso a {fact.spin_layer.value}.",
        approach,
    )


def _missing(condition: Condition, state: ProspectState, observation: TurnObservation) -> list[str]:
    if condition_matches(condition, state, observation):
        return []
    if isinstance(condition, (AllCondition, AnyCondition)):
        children = [
            reason
            for child in condition.conditions
            for reason in _missing(child, state, observation)
        ]
        return (
            children
            if isinstance(condition, AllCondition)
            else ["Bastaba una alternativa: " + " / ".join(children)]
        )
    if isinstance(condition, StateCondition):
        return [f"{condition.metric.value} {condition.operator.value} {condition.value} al cierre."]
    if isinstance(condition, FactCondition):
        return [f"Hecho {condition.fact_key}: {condition.knowledge.value}."]
    if isinstance(condition, ObjectionResolvedCondition):
        return [f"Resolver objeción {condition.objection_code}."]
    if isinstance(condition, ErrorAbsentCondition):
        return [f"Evitar error {condition.error_code}."]
    if isinstance(condition, RelevantQuestionCondition):
        return [f"Pregunta relevante sobre {condition.fact_key}."]
    assert isinstance(condition, AlwaysCondition)
    return []
