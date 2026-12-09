"""Pure deterministic state transitions for a text simulation."""

from dataclasses import replace
from datetime import datetime
from uuid import UUID, uuid4

from app.coaching.domain.models import CoachMode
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
    ScenarioVersion,
    SpinLayer,
)
from app.shared.errors import Conflict, InvalidInput
from app.simulations.domain.models import (
    AvailableFact,
    BranchStatus,
    DiscoveredFact,
    EventScalar,
    EventType,
    EvidenceKind,
    FactProvenance,
    KnownFact,
    LossReason,
    Outcome,
    PainSpeaker,
    PendingTurn,
    PointOfNoReturn,
    ProspectAct,
    ProspectContext,
    ProspectPlan,
    ProspectState,
    QuestionKind,
    QuestionQuality,
    Simulation,
    SimulationBranch,
    SimulationEnd,
    SimulationEvent,
    SimulationSnapshot,
    SimulationStart,
    SimulationStatus,
    SimulationStep,
    SimulationTurn,
    Speaker,
    TurnObservation,
    active_elapsed,
)


class SimulationEngine:
    """Evaluates a sealed scenario without framework or provider dependencies."""

    def start(
        self,
        version: ScenarioVersion,
        participant_membership_id: UUID,
        pain_hypothesis: str,
        seed: int,
        now: datetime,
        coach_mode: CoachMode = CoachMode.OFF,
    ) -> SimulationStart:
        simulation_id = uuid4()
        branch_id = uuid4()
        public = tuple(
            KnownFact(item.key, FactProvenance.PUBLIC, 0)
            for item in version.facts
            if item.is_public
        )
        state = ProspectState(
            interest=_clamp(
                50
                + version.difficulty.public_information_level // 4
                - version.difficulty.resistance // 2
            ),
            trust=_clamp(50 - version.persona.skepticism // 5),
            patience=version.difficulty.initial_patience,
            irritation=0,
            engagement=_clamp(45 + version.persona.verbosity // 10),
            known_facts=public,
        )
        state, unlocked = _refresh_eligibility(version, state, TurnObservation())
        events = [
            _event(
                version.organization_id,
                simulation_id,
                branch_id,
                1,
                EventType.SIMULATION_STARTED,
                now,
                0,
                details=(
                    ("scenario_version_id", str(version.id)),
                    ("engine_version", 1),
                    ("coach_mode", coach_mode.value),
                ),
            )
        ]
        for key in unlocked:
            events.append(
                _event(
                    version.organization_id,
                    simulation_id,
                    branch_id,
                    len(events) + 1,
                    EventType.FACT_UNLOCKED,
                    now,
                    0,
                    details=(("fact_key", key),),
                )
            )
        simulation = Simulation(
            id=simulation_id,
            organization_id=version.organization_id,
            scenario_version_id=version.id,
            participant_membership_id=participant_membership_id,
            active_branch_id=branch_id,
            status=SimulationStatus.RUNNING,
            state=state,
            revision=1,
            turn_index=0,
            event_sequence=len(events),
            seed=seed,
            pain_hypothesis=pain_hypothesis,
            started_at=now,
            coach_mode=coach_mode,
        )
        branch = SimulationBranch(
            branch_id,
            version.organization_id,
            simulation_id,
            BranchStatus.ACTIVE,
            now,
        )
        snapshot = _snapshot(simulation, None, now)
        return SimulationStart(simulation, branch, snapshot, tuple(events))

    def end_call(self, simulation: Simulation, now: datetime) -> SimulationEnd:
        """Close an active call explicitly without inventing a win or loss."""

        if simulation.status is SimulationStatus.ENDED:
            raise Conflict("La simulación ya ha finalizado.")
        if simulation.status is not SimulationStatus.RUNNING:
            raise Conflict("La simulación no admite un cierre manual en su estado actual.")
        sequence = simulation.event_sequence + 1
        ended = replace(
            simulation,
            status=SimulationStatus.ENDED,
            revision=simulation.revision + 1,
            event_sequence=sequence,
            ended_at=now,
            outcome=Outcome.INCOMPLETE,
        )
        event = _event(
            simulation.organization_id,
            simulation.id,
            simulation.active_branch_id,
            sequence,
            EventType.SIMULATION_ENDED,
            now,
            simulation.state.active_seconds,
            details=(("outcome", Outcome.INCOMPLETE.value), ("reason", "participant_ended")),
        )
        return SimulationEnd(ended, _snapshot(ended, None, now), (event,))

    def expire_call(
        self,
        simulation: Simulation,
        version: ScenarioVersion,
        now: datetime,
    ) -> SimulationEnd | None:
        """Close a running call when its server-side deadline has elapsed."""

        if simulation.status in {SimulationStatus.ENDED, SimulationStatus.PAUSED_COACH}:
            return None
        if simulation.status is not SimulationStatus.RUNNING:
            raise Conflict("La simulación no admite comprobar su vencimiento en este estado.")
        if simulation.scenario_version_id != version.id:
            raise InvalidInput("La versión no corresponde a la simulación.")
        limit = version.difficulty.time_limit_seconds
        elapsed = int(active_elapsed(simulation, now))
        if limit is None or elapsed < limit:
            return None
        state = replace(
            simulation.state,
            active_seconds=max(simulation.state.active_seconds, limit),
        )
        sequence = simulation.event_sequence + 1
        ended = replace(
            simulation,
            status=SimulationStatus.ENDED,
            state=state,
            revision=simulation.revision + 1,
            event_sequence=sequence,
            ended_at=now,
            outcome=Outcome.LOST,
            loss_reason=LossReason.TIME_EXPIRED,
        )
        event = _event(
            simulation.organization_id,
            simulation.id,
            simulation.active_branch_id,
            sequence,
            EventType.SIMULATION_ENDED,
            now,
            state.active_seconds,
            details=(
                ("outcome", Outcome.LOST.value),
                ("loss_reason", LossReason.TIME_EXPIRED.value),
                ("reason", "server_deadline"),
            ),
        )
        return SimulationEnd(ended, _snapshot(ended, None, now), (event,))

    def prepare_turn(
        self,
        simulation: Simulation,
        version: ScenarioVersion,
        command_id: UUID,
        expected_revision: int,
        text: str,
        observation: TurnObservation,
        now: datetime,
    ) -> PendingTurn:
        if simulation.status is not SimulationStatus.RUNNING:
            raise Conflict("La simulación ya no acepta turnos.")
        if simulation.revision != expected_revision:
            raise Conflict("La simulación ha avanzado. Recarga antes de enviar otro turno.")
        if simulation.scenario_version_id != version.id:
            raise InvalidInput("La versión no corresponde a la simulación.")
        if not text.strip() or text != text.strip() or len(text) > 12000:
            raise InvalidInput("El turno debe contener texto válido.")

        snapshot = _snapshot(simulation, command_id, now)
        sdr_turn = SimulationTurn(
            uuid4(),
            simulation.organization_id,
            simulation.id,
            simulation.active_branch_id,
            command_id,
            simulation.turn_index + 1,
            Speaker.SDR,
            text,
            simulation.state.active_seconds + observation.elapsed_seconds,
            now,
        )
        sequence = simulation.event_sequence + 1
        events = [
            _event(
                simulation.organization_id,
                simulation.id,
                simulation.active_branch_id,
                sequence,
                EventType.USER_TURN_RECEIVED,
                now,
                sdr_turn.active_seconds,
                sdr_turn.id,
                (("question_kind", observation.question_kind.value),),
            )
        ]
        state, changes = _apply_sdr_rules(simulation.state, version, observation)
        sequence = _append_analysis(
            events, simulation, version, observation, sdr_turn, now, sequence
        )
        for metric, old, new, rule in changes:
            sequence += 1
            events.append(
                _event(
                    simulation.organization_id,
                    simulation.id,
                    simulation.active_branch_id,
                    sequence,
                    EventType.STATE_CHANGED,
                    now,
                    state.active_seconds,
                    sdr_turn.id,
                    (
                        ("metric", metric),
                        ("previous", old),
                        ("current", new),
                        ("rule", rule),
                    ),
                )
            )

        state, resolved = _resolve_objections(version, state, observation)
        for code in resolved:
            sequence += 1
            events.append(
                _event(
                    simulation.organization_id,
                    simulation.id,
                    simulation.active_branch_id,
                    sequence,
                    EventType.OBJECTION_RESOLVED,
                    now,
                    state.active_seconds,
                    sdr_turn.id,
                    (("objection_code", code),),
                )
            )

        state, unlocked = _refresh_eligibility(version, state, observation)
        for key in unlocked:
            sequence += 1
            events.append(
                _event(
                    simulation.organization_id,
                    simulation.id,
                    simulation.active_branch_id,
                    sequence,
                    EventType.FACT_UNLOCKED,
                    now,
                    state.active_seconds,
                    sdr_turn.id,
                    (("fact_key", key),),
                )
            )

        state, triggered = _trigger_objections(version, state, observation)
        for code in triggered:
            sequence += 1
            events.append(
                _event(
                    simulation.organization_id,
                    simulation.id,
                    simulation.active_branch_id,
                    sequence,
                    EventType.OBJECTION_TRIGGERED,
                    now,
                    state.active_seconds,
                    sdr_turn.id,
                    (("objection_code", code),),
                )
            )
        if observation.meeting_requested:
            sequence += 1
            events.append(
                _event(
                    simulation.organization_id,
                    simulation.id,
                    simulation.active_branch_id,
                    sequence,
                    EventType.MEETING_REQUESTED,
                    now,
                    state.active_seconds,
                    sdr_turn.id,
                )
            )

        partial = replace(
            simulation,
            state=state,
            turn_index=sdr_turn.turn_index,
            event_sequence=sequence,
        )
        available = _available_facts(version, state, observation)
        context = ProspectContext(
            version.public_brief,
            version.persona,
            state,
            available,
            state.active_objections,
            observation.meeting_requested,
            simulation.seed,
            reference=(
                ("organization_id", str(simulation.organization_id)),
                ("simulation_id", str(simulation.id)),
                ("branch_id", str(simulation.active_branch_id)),
                ("command_id", str(command_id)),
            ),
        )
        return PendingTurn(
            partial,
            version.id,
            command_id,
            observation,
            snapshot,
            sdr_turn,
            state,
            tuple(events),
            context,
        )

    def complete_turn(
        self,
        pending: PendingTurn,
        version: ScenarioVersion,
        plan: ProspectPlan,
        now: datetime,
        *,
        playback_interrupted: bool = False,
    ) -> SimulationStep:
        if version.id != pending.scenario_version_id:
            raise InvalidInput("La versión no corresponde al turno pendiente.")
        if playback_interrupted:
            plan = ProspectPlan("", ProspectAct.SILENCE)
        available = {item.key: item for item in pending.prospect_context.available_facts}
        unknown = set(plan.reveal_fact_keys) - set(available)
        if unknown:
            raise InvalidInput("El prospecto intentó revelar un fact no autorizado.")
        if plan.act is ProspectAct.ACCEPT_MEETING and not pending.observation.meeting_requested:
            raise InvalidInput("El prospecto no puede aceptar una reunión que no fue solicitada.")

        simulation = pending.simulation
        state = pending.state
        sequence = simulation.event_sequence
        prospect_turn = SimulationTurn(
            uuid4(),
            simulation.organization_id,
            simulation.id,
            simulation.active_branch_id,
            pending.command_id,
            simulation.turn_index + 1,
            Speaker.PROSPECT,
            plan.text,
            state.active_seconds,
            now,
        )
        events = list(pending.events)
        discovered: list[DiscoveredFact] = []
        facts_by_key = {item.key: item for item in version.facts}
        if plan.observation is not None:
            if plan.observation.pain_speaker not in {None, PainSpeaker.PROSPECT}:
                raise InvalidInput("El análisis del prospecto no puede atribuir pain al SDR.")
            if plan.observation.pain_speaker is PainSpeaker.PROSPECT:
                grounded = any(
                    item.kind is EvidenceKind.PAIN
                    and item.accepted
                    and item.source == "sealed"
                    and item.value in plan.reveal_fact_keys
                    and item.value in facts_by_key
                    and not facts_by_key[item.value].is_public
                    and not facts_by_key[item.value].is_noise
                    and facts_by_key[item.value].spin_layer is SpinLayer.PROBLEM
                    and item.quote == facts_by_key[item.value].description
                    for item in plan.observation.evidence
                )
                if (
                    not grounded
                    or pending.observation.pain_speaker is not None
                    or pending.observation.question_kind is not QuestionKind.OPEN
                    or pending.observation.question_quality is QuestionQuality.LEADING
                ):
                    raise InvalidInput(
                        "El pain del prospecto necesita evidencia propia del escenario."
                    )
                state = replace(state, pain_speaker=PainSpeaker.PROSPECT)
            sequence = _append_analysis(
                events, simulation, version, plan.observation, prospect_turn, now, sequence
            )
        known = {item.key: item for item in state.known_facts}
        for key in plan.reveal_fact_keys:
            if key in known:
                continue
            fact = facts_by_key[key]
            provenance = (
                FactProvenance.DISCOVERED_BY_QUESTION
                if key in pending.observation.relevant_fact_keys
                else FactProvenance.VOLUNTEERED_BY_PROSPECT
            )
            known[key] = KnownFact(key, provenance, prospect_turn.turn_index)
            evidence = DiscoveredFact(
                uuid4(),
                simulation.organization_id,
                simulation.id,
                simulation.active_branch_id,
                version.id,
                fact.id,
                key,
                prospect_turn.id,
                pending.sdr_turn.id
                if provenance is FactProvenance.DISCOVERED_BY_QUESTION
                else None,
                provenance,
                state.pain_speaker if fact.spin_layer is SpinLayer.PROBLEM else None,
                now,
            )
            discovered.append(evidence)
            sequence += 1
            event_type = (
                EventType.FACT_DISCOVERED
                if provenance is FactProvenance.DISCOVERED_BY_QUESTION
                else EventType.FACT_VOLUNTEERED
            )
            events.append(
                _event(
                    simulation.organization_id,
                    simulation.id,
                    simulation.active_branch_id,
                    sequence,
                    event_type,
                    now,
                    state.active_seconds,
                    prospect_turn.id,
                    (("fact_key", key), ("provenance", provenance.value)),
                )
            )
        state = replace(state, known_facts=tuple(sorted(known.values(), key=lambda item: item.key)))
        sequence += 1
        last_turn = pending.sdr_turn if playback_interrupted else prospect_turn
        events.append(
            _event(
                simulation.organization_id,
                simulation.id,
                simulation.active_branch_id,
                sequence,
                EventType.PROSPECT_PLAYBACK_INTERRUPTED
                if playback_interrupted
                else EventType.PROSPECT_TURN_GENERATED,
                now,
                state.active_seconds,
                last_turn.id,
                () if playback_interrupted else (("act", plan.act.value),),
            )
        )

        point = simulation.point_of_no_return
        if point is None:
            point_data = _point_of_no_return(state, pending.observation)
            if point_data is not None:
                cause, rule = point_data
                sequence += 1
                point = PointOfNoReturn(
                    pending.sdr_turn.turn_index,
                    sequence,
                    now,
                    cause,
                    rule,
                )
                events.append(
                    _event(
                        simulation.organization_id,
                        simulation.id,
                        simulation.active_branch_id,
                        sequence,
                        EventType.POINT_OF_NO_RETURN_REACHED,
                        now,
                        state.active_seconds,
                        pending.sdr_turn.id,
                        (("cause", cause), ("rule", rule)),
                    )
                )

        status = SimulationStatus.RUNNING
        outcome: Outcome | None = None
        loss_reason: LossReason | None = None
        ended_at: datetime | None = None
        if _time_expired(version, state):
            status, outcome, loss_reason = (
                SimulationStatus.ENDED,
                Outcome.LOST,
                LossReason.TIME_EXPIRED,
            )
        elif plan.act is ProspectAct.HANG_UP:
            status, outcome, loss_reason = (
                SimulationStatus.ENDED,
                Outcome.LOST,
                LossReason.HANG_UP,
            )
        elif plan.act is ProspectAct.ACCEPT_MEETING:
            if point is not None:
                status, outcome, loss_reason = (
                    SimulationStatus.ENDED,
                    Outcome.LOST,
                    _loss_from_point(point),
                )
            else:
                status = SimulationStatus.ENDED
                outcome = (
                    Outcome.QUALIFIED_MEETING_BOOKED
                    if _qualified_meeting(version, state)
                    else Outcome.MEETING_BOOKED
                )
            sequence += 1
            events.append(
                _event(
                    simulation.organization_id,
                    simulation.id,
                    simulation.active_branch_id,
                    sequence,
                    EventType.MEETING_ACCEPTED,
                    now,
                    state.active_seconds,
                    prospect_turn.id,
                    (("qualified", outcome is Outcome.QUALIFIED_MEETING_BOOKED),),
                )
            )
        elif plan.act is ProspectAct.REJECT_MEETING:
            sequence += 1
            events.append(
                _event(
                    simulation.organization_id,
                    simulation.id,
                    simulation.active_branch_id,
                    sequence,
                    EventType.MEETING_REJECTED,
                    now,
                    state.active_seconds,
                    prospect_turn.id,
                )
            )

        if status is SimulationStatus.ENDED:
            ended_at = now
            sequence += 1
            events.append(
                _event(
                    simulation.organization_id,
                    simulation.id,
                    simulation.active_branch_id,
                    sequence,
                    EventType.SIMULATION_ENDED,
                    now,
                    state.active_seconds,
                    last_turn.id,
                    (
                        ("outcome", outcome.value if outcome else None),
                        ("loss_reason", loss_reason.value if loss_reason else None),
                    ),
                )
            )
        updated = replace(
            simulation,
            status=status,
            state=state,
            revision=simulation.revision + 1,
            turn_index=last_turn.turn_index,
            event_sequence=sequence,
            ended_at=ended_at,
            outcome=outcome,
            loss_reason=loss_reason,
            point_of_no_return=point,
            practice_seconds=simulation.practice_seconds + pending.observation.elapsed_seconds,
        )
        return SimulationStep(
            updated,
            pending.snapshot,
            (pending.sdr_turn,) if playback_interrupted else (pending.sdr_turn, prospect_turn),
            tuple(events),
            tuple(discovered),
        )


def condition_matches(
    condition: Condition,
    state: ProspectState,
    observation: TurnObservation,
) -> bool:
    if isinstance(condition, AlwaysCondition):
        return True
    if isinstance(condition, AllCondition):
        return all(condition_matches(item, state, observation) for item in condition.conditions)
    if isinstance(condition, AnyCondition):
        return any(condition_matches(item, state, observation) for item in condition.conditions)
    if isinstance(condition, StateCondition):
        current = int(getattr(state, condition.metric.value))
        if condition.operator is ComparisonOperator.AT_LEAST:
            return current >= condition.value
        return current <= condition.value
    if isinstance(condition, FactCondition):
        known = {item.key: item for item in state.known_facts}
        fact = known.get(condition.fact_key)
        if fact is None:
            return False
        if condition.knowledge is FactKnowledge.REVEALED:
            return True
        return fact.provenance is FactProvenance.DISCOVERED_BY_QUESTION
    if isinstance(condition, ObjectionResolvedCondition):
        return condition.objection_code in state.resolved_objections
    if isinstance(condition, RelevantQuestionCondition):
        return condition.fact_key in observation.relevant_fact_keys
    if isinstance(condition, ErrorAbsentCondition):
        return condition.error_code not in state.current_errors
    return False


def _apply_sdr_rules(
    state: ProspectState,
    version: ScenarioVersion,
    observation: TurnObservation,
) -> tuple[ProspectState, list[tuple[str, int, int, str]]]:
    values = {
        "interest": state.interest,
        "trust": state.trust,
        "patience": state.patience,
        "irritation": state.irritation,
        "engagement": state.engagement,
    }
    changes: list[tuple[str, int, int, str]] = []

    def change(metric: str, delta: int, rule: str) -> None:
        old = values[metric]
        new = _clamp(old + delta)
        values[metric] = new
        if new != old:
            changes.append((metric, old, new, rule))

    errors = list(observation.error_codes)
    if observation.question_kind is QuestionKind.OPEN and observation.relevant_fact_keys:
        change("trust", 8, "relevant_open_question")
        change("engagement", 6, "relevant_open_question")
        change("interest", 4, "relevant_open_question")
        consecutive_closed = 0
        turns_without_question = 0
    elif observation.question_kind is QuestionKind.UNKNOWN:
        consecutive_closed = state.consecutive_closed_questions
        turns_without_question = state.turns_without_question
    elif observation.question_kind is QuestionKind.OPEN:
        consecutive_closed = 0
        turns_without_question = 0
    elif observation.question_kind is QuestionKind.CLOSED:
        if observation.relevant_fact_keys:
            change("trust", 3, "relevant_closed_question")
            change("engagement", 2, "relevant_closed_question")
        consecutive_closed = state.consecutive_closed_questions + 1
        turns_without_question = 0
        if consecutive_closed >= 3:
            change("patience", -10, "closed_question_streak")
            change("irritation", 8, "closed_question_streak")
    else:
        consecutive_closed = 0
        turns_without_question = state.turns_without_question + 1
        change("patience", -4, "turn_without_question")
        change("engagement", -3, "turn_without_question")

    private_known = any(item.provenance is not FactProvenance.PUBLIC for item in state.known_facts)
    if observation.pitch_attempted and not private_known:
        if "premature_pitch" not in errors:
            errors.append("premature_pitch")
        change("interest", -18, "premature_pitch")
        change("trust", -12, "premature_pitch")
        change("patience", -10, "premature_pitch")
        change("irritation", 15, "premature_pitch")
    elif observation.pitch_attempted:
        change("interest", 6, "informed_pitch")

    problem_known = _has_discovered_layer(version, state, SpinLayer.PROBLEM)
    if observation.meeting_requested and not problem_known:
        if "premature_meeting" not in errors:
            errors.append("premature_meeting")
        change("trust", -10, "premature_meeting")
        change("patience", -10, "premature_meeting")
        change("irritation", 10, "premature_meeting")

    error_deltas = {
        "bad_opener": (("trust", -25), ("patience", -30), ("irritation", 15)),
        "misattributed_pain": (("trust", -25), ("interest", -10), ("irritation", 20)),
        "interrupting": (("trust", -15), ("patience", -20), ("irritation", 20)),
        "unsupported_claim": (("trust", -35), ("irritation", 30)),
    }
    for code in observation.error_codes:
        for metric, delta in error_deltas.get(code, ()):
            change(metric, delta, code)

    return (
        ProspectState(
            **values,
            active_seconds=state.active_seconds + observation.elapsed_seconds,
            consecutive_closed_questions=consecutive_closed,
            turns_without_question=turns_without_question,
            eligible_fact_keys=state.eligible_fact_keys,
            known_facts=state.known_facts,
            active_objections=state.active_objections,
            resolved_objections=state.resolved_objections,
            current_errors=tuple(sorted(errors)),
            pain_speaker=observation.pain_speaker or state.pain_speaker,
        ),
        changes,
    )


def _refresh_eligibility(
    version: ScenarioVersion,
    state: ProspectState,
    observation: TurnObservation,
) -> tuple[ProspectState, tuple[str, ...]]:
    previous = set(state.eligible_fact_keys)
    eligible = set(previous)
    dependencies = {item.key: item for item in state.known_facts}
    for fact in version.facts:
        if fact.allowed_disclosure is AllowedDisclosure.NEVER_DURING_CALL:
            continue
        if not fact.is_public and state.trust < version.difficulty.unlock_threshold:
            continue
        fact_dependencies = [item for item in version.dependencies if item.fact_key == fact.key]
        dependency_match = all(
            item.prerequisite_fact_key in dependencies
            and (
                item.required_provenance is RequiredProvenance.REVEALED
                or dependencies[item.prerequisite_fact_key].provenance
                is FactProvenance.DISCOVERED_BY_QUESTION
            )
            for item in fact_dependencies
        )
        if dependency_match and condition_matches(fact.unlock_condition, state, observation):
            eligible.add(fact.key)
    ordered = tuple(sorted(eligible))
    return replace(state, eligible_fact_keys=ordered), tuple(sorted(eligible - previous))


def _available_facts(
    version: ScenarioVersion,
    state: ProspectState,
    observation: TurnObservation,
) -> tuple[AvailableFact, ...]:
    known = {item.key for item in state.known_facts}
    eligible = set(state.eligible_fact_keys)
    available: list[AvailableFact] = []
    for fact in version.facts:
        may_reveal = fact.key in known or (
            fact.key in eligible
            and (
                fact.key in observation.relevant_fact_keys
                or fact.allowed_disclosure
                in {AllowedDisclosure.PUBLIC, AllowedDisclosure.MAY_VOLUNTEER_WHEN_ELIGIBLE}
            )
        )
        if may_reveal:
            available.append(
                AvailableFact(fact.id, fact.key, fact.name, fact.description, fact.is_public)
            )
    return tuple(available)


def _resolve_objections(
    version: ScenarioVersion,
    state: ProspectState,
    observation: TurnObservation,
) -> tuple[ProspectState, tuple[str, ...]]:
    active = set(state.active_objections)
    resolved = set(state.resolved_objections)
    newly: list[str] = []
    for objection in version.objections:
        if objection.code not in active:
            continue
        if observation.addressed_objection != objection.code:
            continue
        if condition_matches(objection.resolution_condition, state, observation):
            active.remove(objection.code)
            resolved.add(objection.code)
            newly.append(objection.code)
    return (
        replace(
            state,
            active_objections=tuple(sorted(active)),
            resolved_objections=tuple(sorted(resolved)),
        ),
        tuple(newly),
    )


def _trigger_objections(
    version: ScenarioVersion,
    state: ProspectState,
    observation: TurnObservation,
) -> tuple[ProspectState, tuple[str, ...]]:
    active = set(state.active_objections)
    resolved = set(state.resolved_objections)
    candidates = sorted(version.objections, key=lambda item: (-item.priority, item.code))
    newly: list[str] = []
    for objection in candidates:
        if objection.code in active or objection.code in resolved:
            continue
        if condition_matches(objection.trigger_condition, state, observation):
            active.add(objection.code)
            newly.append(objection.code)
    return replace(state, active_objections=tuple(sorted(active))), tuple(newly)


def _point_of_no_return(
    state: ProspectState,
    observation: TurnObservation,
) -> tuple[str, str] | None:
    if "bad_opener" in observation.error_codes and state.patience <= 10:
        return "La apertura agotó la paciencia del prospecto.", "bad_opener_patience"
    if state.trust <= 15:
        return "La confianza cayó por debajo del nivel recuperable.", "trust_floor"
    if state.patience <= 10:
        return "La paciencia cayó por debajo del nivel recuperable.", "patience_floor"
    if state.irritation >= 85:
        return "La irritación superó el nivel recuperable.", "irritation_ceiling"
    return None


def _loss_from_point(point: PointOfNoReturn) -> LossReason:
    if point.rule_code.startswith("bad_opener"):
        return LossReason.BAD_OPENER
    return LossReason.TRUST_LOST


def _qualified_meeting(version: ScenarioVersion, state: ProspectState) -> bool:
    return (
        _has_discovered_layer(version, state, SpinLayer.PROBLEM)
        and _has_discovered_layer(version, state, SpinLayer.IMPLICATION)
        and state.pain_speaker is PainSpeaker.PROSPECT
    )


def _has_discovered_layer(
    version: ScenarioVersion,
    state: ProspectState,
    layer: SpinLayer,
) -> bool:
    discovered = {
        item.key
        for item in state.known_facts
        if item.provenance is FactProvenance.DISCOVERED_BY_QUESTION
    }
    return any(
        item.key in discovered
        and item.spin_layer is layer
        and not item.is_noise
        and not item.is_public
        for item in version.facts
    )


def _time_expired(version: ScenarioVersion, state: ProspectState) -> bool:
    limit = version.difficulty.time_limit_seconds
    return limit is not None and state.active_seconds >= limit


def _snapshot(simulation: Simulation, command_id: UUID | None, now: datetime) -> SimulationSnapshot:
    return SimulationSnapshot(
        uuid4(),
        simulation.organization_id,
        simulation.id,
        simulation.active_branch_id,
        command_id,
        simulation.revision,
        simulation.turn_index,
        simulation.event_sequence,
        simulation.status,
        simulation.state,
        simulation.outcome,
        simulation.loss_reason,
        simulation.point_of_no_return,
        now,
    )


def _event(
    organization_id: UUID,
    simulation_id: UUID,
    branch_id: UUID,
    sequence: int,
    event_type: EventType,
    occurred_at: datetime,
    active_seconds: int,
    turn_id: UUID | None = None,
    details: tuple[tuple[str, EventScalar], ...] = (),
) -> SimulationEvent:
    return SimulationEvent(
        uuid4(),
        organization_id,
        simulation_id,
        branch_id,
        sequence,
        event_type,
        occurred_at,
        active_seconds,
        turn_id,
        details,
    )


def _append_analysis(
    events: list[SimulationEvent],
    simulation: Simulation,
    version: ScenarioVersion,
    observation: TurnObservation,
    turn: SimulationTurn,
    now: datetime,
    sequence: int,
) -> int:
    if not observation.analysis_metadata:
        return sequence
    details: tuple[tuple[str, EventScalar], ...] = (
        ("speaker", turn.speaker.value),
        ("question_kind", observation.question_kind.value),
        ("question_quality", observation.question_quality.value),
        ("pitch_attempted", observation.pitch_attempted),
        ("meeting_requested", observation.meeting_requested),
        ("pain_speaker", observation.pain_speaker.value if observation.pain_speaker else None),
        ("addressed_objection", observation.addressed_objection),
        ("word_count", observation.word_count),
        ("monologue", observation.monologue),
        (
            "premature_pitch",
            observation.pitch_attempted
            and turn.speaker is Speaker.SDR
            and not any(
                item.provenance is not FactProvenance.PUBLIC
                for item in simulation.state.known_facts
            ),
        ),
        (
            "premature_meeting",
            observation.meeting_requested
            and turn.speaker is Speaker.SDR
            and not _has_discovered_layer(version, simulation.state, SpinLayer.PROBLEM),
        ),
        *observation.analysis_metadata,
    )
    sequence += 1
    events.append(
        _event(
            simulation.organization_id,
            simulation.id,
            simulation.active_branch_id,
            sequence,
            EventType.TURN_ANALYZED,
            now,
            turn.active_seconds,
            turn.id,
            details,
        )
    )
    for evidence in observation.evidence:
        if turn.text[evidence.start : evidence.end] != evidence.quote:
            raise InvalidInput("La cita de análisis no existe en el turno.")
        sequence += 1
        events.append(
            _event(
                simulation.organization_id,
                simulation.id,
                simulation.active_branch_id,
                sequence,
                EventType.ANALYSIS_EVIDENCE,
                now,
                turn.active_seconds,
                turn.id,
                (
                    ("kind", evidence.kind.value),
                    ("start", evidence.start),
                    ("end", evidence.end),
                    ("quote", evidence.quote),
                    ("source", evidence.source),
                    ("confidence", evidence.confidence),
                    ("value", evidence.value),
                    ("accepted", evidence.accepted),
                ),
            )
        )
    return sequence


def _clamp(value: int) -> int:
    return max(0, min(100, value))
