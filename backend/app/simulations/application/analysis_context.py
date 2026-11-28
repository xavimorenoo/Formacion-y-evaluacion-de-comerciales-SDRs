"""Only dependency-ready topic names and active objection statements cross the analyzer port."""

from app.scenarios.domain.models import AllowedDisclosure, RequiredProvenance, ScenarioVersion
from app.simulations.domain.models import (
    AnalysisContext,
    ConversationMessage,
    FactProvenance,
    FactTopic,
    ObjectionTopic,
    Simulation,
)


def analysis_context(
    version: ScenarioVersion,
    simulation: Simulation,
    history: tuple[ConversationMessage, ...],
    reference: tuple[tuple[str, str], ...],
) -> AnalysisContext:
    known = {item.key: item for item in simulation.state.known_facts}
    topics = []
    for fact in version.facts:
        if fact.allowed_disclosure is AllowedDisclosure.NEVER_DURING_CALL:
            continue
        dependencies = [item for item in version.dependencies if item.fact_key == fact.key]
        if not all(
            item.prerequisite_fact_key in known
            and (
                item.required_provenance is RequiredProvenance.REVEALED
                or known[item.prerequisite_fact_key].provenance
                is FactProvenance.DISCOVERED_BY_QUESTION
            )
            for item in dependencies
        ):
            continue
        topics.append(FactTopic(fact.key, fact.name))
        if len(topics) == 32:
            break
    return AnalysisContext(
        fact_topics=tuple(topics),
        objections=tuple(
            ObjectionTopic(item.code, item.statement, item.allowed_responses)
            for item in version.objections
            if item.code in simulation.state.active_objections
        ),
        conversation=history,
        reference=reference,
    )
