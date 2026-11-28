"""Evidence for actual sealed problem descriptions, never an SDR's suggested pain."""

from dataclasses import replace

from app.scenarios.domain.models import ScenarioVersion, SpinLayer
from app.simulations.domain.conversation_rules import analyze_rules
from app.simulations.domain.models import (
    AnalysisContext,
    EvidenceKind,
    PainSpeaker,
    ProspectPlan,
    QuestionKind,
    QuestionQuality,
    Speaker,
    TurnEvidence,
    TurnObservation,
)


def observe_prospect(
    plan: ProspectPlan, version: ScenarioVersion, question: TurnObservation
) -> ProspectPlan:
    observation = analyze_rules(plan.text, AnalysisContext(speaker=Speaker.PROSPECT))
    # Lexical pain in a canned reply alone cannot qualify a meeting. Require a sealed
    # private problem description actually rendered after a non-leading open question.
    pain = None
    evidence = [
        replace(item, accepted=False) if item.kind is EvidenceKind.PAIN else item
        for item in observation.evidence
    ]
    if (
        question.question_kind is QuestionKind.OPEN
        and question.question_quality is not QuestionQuality.LEADING
        and question.pain_speaker is None
    ):
        for fact in version.facts:
            if (
                fact.key not in plan.reveal_fact_keys
                or fact.is_public
                or fact.is_noise
                or fact.spin_layer is not SpinLayer.PROBLEM
            ):
                continue
            start = plan.text.find(fact.description)
            if start >= 0:
                evidence.append(
                    TurnEvidence(
                        EvidenceKind.PAIN,
                        start,
                        start + len(fact.description),
                        fact.description,
                        "sealed",
                        100,
                        fact.key,
                    )
                )
                pain = PainSpeaker.PROSPECT
    observation = replace(
        observation,
        pain_speaker=pain,
        evidence=tuple(evidence),
        analysis_metadata=(("analysis_version", 1), ("provider", "sealed_rules")),
    )
    return replace(plan, observation=observation)
