"""Objective scores use confirmed effective history, never provider-assigned totals."""

import hashlib
import json
from dataclasses import asdict, replace

from app.scenarios.domain.models import AllowedDisclosure, ScenarioVersion, SpinLayer
from app.shared.errors import Conflict
from app.simulations.domain.conversation_rules import count_words
from app.simulations.domain.lineage import effective_replay
from app.simulations.domain.models import (
    DiscoveredFact,
    EventType,
    FactProvenance,
    Outcome,
    PainSpeaker,
    SimulationReplay,
    SimulationStatus,
    Speaker,
    active_elapsed,
)

from .models import (
    RUBRIC_VERSION,
    Criterion,
    EvaluationMetrics,
    EvaluationResult,
    FactResult,
    Grade,
    LossPoint,
    ScoreDimension,
    SemanticEvaluation,
    SpinScore,
)
from .opportunities import missed_opportunity


def source_hash(replay: SimulationReplay, version: ScenarioVersion) -> str:
    content = {
        "rubric": RUBRIC_VERSION,
        "scenario": version.content_hash,
        "history": asdict(replay),
    }
    encoded = json.dumps(content, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(encoded.encode()).hexdigest()


def evaluate(replay: SimulationReplay, version: ScenarioVersion) -> EvaluationResult:
    simulation = replay.simulation
    if (
        simulation.status is not SimulationStatus.ENDED
        or simulation.coach_intervention_id
        or simulation.organization_id != version.organization_id
        or simulation.scenario_version_id != version.id
    ):
        raise Conflict("Finaliza la llamada y resuelve el coach antes de evaluarla.")
    digest = source_hash(replay, version)
    effective = effective_replay(replay)
    scorable = tuple(
        fact
        for fact in version.facts
        if not fact.is_public
        and not fact.is_noise
        and fact.allowed_disclosure is not AllowedDisclosure.NEVER_DURING_CALL
    )
    discoveries: dict[str, DiscoveredFact] = {}
    for item in effective.discovered_facts:
        prior = discoveries.get(item.fact_key)
        if prior is None or (
            prior.provenance is not FactProvenance.DISCOVERED_BY_QUESTION
            and item.provenance is FactProvenance.DISCOVERED_BY_QUESTION
        ):
            discoveries[item.fact_key] = item
    facts = tuple(
        FactResult(
            fact.key,
            fact.name,
            fact.description,
            fact.spin_layer,
            fact.weight,
            discoveries[fact.key].provenance,
            discoveries[fact.key].prospect_turn_id,
            discoveries[fact.key].question_turn_id,
            discoveries[fact.key].pain_speaker,
        )
        for fact in scorable
        if fact.key in discoveries
    )
    spin: list[SpinScore] = []
    for layer in SpinLayer:
        possible = sum(fact.weight for fact in scorable if fact.spin_layer is layer)
        found = sum(
            fact.weight
            for fact in facts
            if fact.layer is layer and fact.provenance is FactProvenance.DISCOVERED_BY_QUESTION
        )
        volunteered = sum(
            fact.weight
            for fact in facts
            if fact.layer is layer and fact.provenance is FactProvenance.VOLUNTEERED_BY_PROSPECT
        )
        spin.append(
            SpinScore(
                layer,
                possible,
                found,
                volunteered,
                round(100 * (found + volunteered * 0.25) / possible, 2) if possible else None,
            )
        )
    total = sum(item.possible_weight for item in spin)
    extraction = (
        round(
            100
            * sum(item.discovered_weight + item.volunteered_weight * 0.25 for item in spin)
            / total,
            2,
        )
        if total
        else None
    )
    events = effective.events
    analyses = {
        event.turn_id: dict(event.details)
        for event in events
        if event.event_type in {EventType.TURN_ANALYZED, EventType.USER_TURN_RECEIVED}
    }
    sdr = tuple(turn for turn in effective.turns if turn.speaker is Speaker.SDR)
    words = {
        speaker: sum(count_words(turn.text) for turn in effective.turns if turn.speaker is speaker)
        for speaker in Speaker
    }
    total_words = sum(words.values())

    def count(kind: EventType) -> int:
        return sum(event.event_type is kind for event in events)

    noise_keys = {fact.key for fact in version.facts if fact.is_noise}
    noise_ids = {
        event.turn_id
        for event in events
        if event.event_type is EventType.ANALYSIS_EVIDENCE
        and dict(event.details).get("kind") == "FACT_CANDIDATE"
        and dict(event.details).get("accepted") is True
        and dict(event.details).get("value") in noise_keys
    }
    noise_ids.update(
        item.question_turn_id
        for item in effective.discovered_facts
        if item.fact_key in noise_keys and item.question_turn_id is not None
    )
    noise_turns = [turn for turn in sdr if turn.id in noise_ids]
    previous_seconds = {
        turn.id: turn.active_seconds - (sdr[i - 1].active_seconds if i else 0)
        for i, turn in enumerate(sdr)
    }
    point = simulation.point_of_no_return
    point_turn = next(
        (turn.id for turn in sdr if point and turn.turn_index == point.turn_index), None
    )
    assert simulation.outcome is not None and simulation.ended_at is not None
    metrics = EvaluationMetrics(
        words[Speaker.SDR],
        words[Speaker.PROSPECT],
        round(100 * words[Speaker.SDR] / total_words, 2) if total_words else None,
        round(100 * words[Speaker.PROSPECT] / total_words, 2) if total_words else None,
        "TEXT_WORDS_APPROXIMATION",
        sum(analyses.get(turn.id, {}).get("question_kind") == "OPEN" for turn in sdr),
        sum(analyses.get(turn.id, {}).get("question_kind") == "CLOSED" for turn in sdr),
        sum(analyses.get(turn.id, {}).get("question_kind") == "UNKNOWN" for turn in sdr),
        len(noise_turns),
        sum(previous_seconds[turn.id] for turn in noise_turns),
        int(active_elapsed(simulation, simulation.ended_at)),
        simulation.state.active_seconds,
        simulation.practice_seconds,
        simulation.rewind_count,
        len(effective.interventions),
        len(replay.interventions) - len(effective.interventions),
        simulation.rewind_count > 0
        or bool(replay.interventions)
        or any(
            event.event_type in {EventType.SIMULATION_STARTED, EventType.COACH_MODE_CHANGED}
            and (
                dict(event.details).get("coach_mode") == "ON"
                or dict(event.details).get("mode") == "ON"
            )
            for event in replay.events
        ),
        simulation.state.pain_speaker,
        count(EventType.MEETING_REQUESTED),
        count(EventType.MEETING_ACCEPTED) > 0,
        simulation.outcome is Outcome.QUALIFIED_MEETING_BOOKED,
        count(EventType.MEETING_REJECTED),
        simulation.outcome,
        simulation.loss_reason,
        LossPoint(
            point_turn,
            point.turn_index,
            point.event_sequence,
            point.occurred_at.isoformat(),
            point.cause,
            point.rule_code,
        )
        if point
        else None,
    )
    meeting_score = (
        100
        if metrics.meeting_qualified
        else 40
        if simulation.outcome is Outcome.MEETING_BOOKED
        else 0
    )
    pain_score = (
        100
        if metrics.pain_speaker is PainSpeaker.PROSPECT
        else 25
        if metrics.pain_speaker is PainSpeaker.SHARED_AMBIGUOUS
        else 0
    )
    # No eligible facts means extraction is N/A; redistribute only its objective weight.
    components = [(extraction, 0.60), (meeting_score, 0.25), (pain_score, 0.15)]
    denominator = sum(weight for value, weight in components if value is not None)
    overall = round(
        sum(value * weight for value, weight in components if value is not None) / denominator, 2
    )
    unlocked = {
        str(dict(event.details).get("fact_key"))
        for event in events
        if event.event_type is EventType.FACT_UNLOCKED
    }
    return EvaluationResult(
        RUBRIC_VERSION,
        digest,
        version.content_hash,
        simulation.id,
        simulation.active_branch_id,
        simulation.revision,
        overall,
        tuple(spin),
        (
            ScoreDimension("Information Extraction", extraction, "WEIGHTED_FACTS_100_25"),
            ScoreDimension("Meeting Quality", meeting_score, "CONFIRMED_OUTCOME"),
        ),
        facts,
        tuple(
            missed_opportunity(fact, version, simulation.state, fact.key in unlocked)
            for fact in scorable
            if fact.key not in discoveries
        ),
        tuple(fact.key for fact in version.facts if fact not in scorable),
        metrics,
        SemanticEvaluation("PENDING"),
    )


def with_semantic(result: EvaluationResult, semantic: SemanticEvaluation) -> EvaluationResult:
    grades = {Grade.NEEDS_WORK: 25, Grade.ADEQUATE: 65, Grade.STRONG: 100}
    dimensions = list(result.dimensions)
    for criterion in Criterion:
        values = [
            grades[item.grade]
            for item in semantic.feedback
            if item.criterion is criterion and item.accepted
        ]
        dimensions.append(
            ScoreDimension(
                criterion.value,
                round(sum(values) / len(values), 2) if values else None,
                "EVIDENCED_SEMANTIC_GRADE",
            )
        )
    return replace(result, dimensions=tuple(dimensions), semantic=semantic)
