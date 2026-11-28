"""Controlled event labels and exact transcript evidence for the read model."""

from uuid import UUID

from app.evaluations.domain.report import ReportAnnotation, ReportEvent, ReportTurn
from app.scenarios.domain.models import ScenarioVersion
from app.simulations.domain.models import EventType, SimulationEvent, SimulationReplay

_EVENT_LABELS = {
    EventType.SIMULATION_STARTED: "Inicio de la llamada",
    EventType.FACT_DISCOVERED: "Hecho descubierto por pregunta",
    EventType.FACT_VOLUNTEERED: "Hecho ofrecido por el prospecto",
    EventType.OBJECTION_TRIGGERED: "Objeción planteada",
    EventType.OBJECTION_RESOLVED: "Objeción resuelta",
    EventType.POINT_OF_NO_RETURN_REACHED: "Punto de no retorno",
    EventType.MEETING_REQUESTED: "Reunión solicitada",
    EventType.MEETING_ACCEPTED: "Reunión aceptada",
    EventType.MEETING_REJECTED: "Reunión rechazada",
    EventType.SIMULATION_ENDED: "Fin de la llamada",
    EventType.COACH_INTERVENED: "Intervención del coach",
    EventType.COACH_RESUMED: "Llamada reanudada",
    EventType.COACH_MODE_CHANGED: "Modo del coach cambiado",
    EventType.REWIND_APPLIED: "Reintento aplicado",
}
_METRICS = {
    "interest": "Interés",
    "trust": "Confianza",
    "patience": "Paciencia",
    "irritation": "Irritación",
    "engagement": "Participación",
}
_QUESTIONS = {
    "OPEN": "Pregunta abierta",
    "CLOSED": "Pregunta cerrada",
    "UNKNOWN": "Pregunta ambigua",
}
_QUALITY = {
    "FOCUSED": "Pregunta enfocada",
    "VAGUE": "Pregunta vaga",
    "LEADING": "Pregunta dirigida",
    "MULTIPLE": "Preguntas múltiples",
}
_EVIDENCE = {
    "QUESTION": "Pregunta",
    "PITCH": "Propuesta comercial",
    "MEETING": "Petición de reunión",
    "PAIN": "Formulación de dolor",
    "QUALITY": "Calidad de pregunta",
    "MONOLOGUE": "Monólogo",
    "FACT_CANDIDATE": "Tema relacionado con un hecho",
    "OBJECTION_HANDLING": "Tratamiento de objeción",
}


def report_turns(replay: SimulationReplay) -> tuple[ReportTurn, ...]:
    annotations: dict[UUID, list[ReportAnnotation]] = {turn.id: [] for turn in replay.turns}
    texts = {turn.id: turn.text for turn in replay.turns}
    for event in sorted(replay.events, key=lambda item: item.sequence):
        if event.turn_id not in annotations:
            continue
        assert event.turn_id is not None
        details = dict(event.details)
        if event.event_type is EventType.TURN_ANALYZED:
            labels = [
                _QUESTIONS.get(str(details.get("question_kind"))),
                _QUALITY.get(str(details.get("question_quality"))),
                "Propuesta comercial" if details.get("pitch_attempted") else None,
                "Petición de reunión" if details.get("meeting_requested") else None,
                "Monólogo" if details.get("monologue") else None,
            ]
            annotations[event.turn_id].extend(
                ReportAnnotation(label, "observation", True) for label in labels if label
            )
        if event.event_type is EventType.ANALYSIS_EVIDENCE:
            start, end, quote = details.get("start"), details.get("end"), details.get("quote")
            if (
                type(start) is int
                and type(end) is int
                and isinstance(quote, str)
                and 0 <= start < end <= len(texts[event.turn_id])
                and texts[event.turn_id][start:end] == quote
            ):
                confidence = details.get("confidence")
                annotations[event.turn_id].append(
                    ReportAnnotation(
                        _EVIDENCE.get(str(details.get("kind")), "Evidencia"),
                        str(details.get("source", "rule")),
                        details.get("accepted") is True,
                        start,
                        end,
                        quote,
                        confidence if type(confidence) is int else None,
                    )
                )
    return tuple(
        ReportTurn(
            turn.id,
            turn.turn_index,
            turn.speaker,
            turn.text,
            turn.active_seconds,
            tuple(annotations[turn.id]),
        )
        for turn in replay.turns
    )


def report_timeline(replay: SimulationReplay, version: ScenarioVersion) -> tuple[ReportEvent, ...]:
    facts = {fact.key: fact.name for fact in version.facts}
    turns = {turn.id for turn in replay.turns}
    items: list[ReportEvent] = []
    for event in sorted(replay.events, key=lambda item: item.sequence):
        label = _event_label(event, facts)
        if label:
            items.append(
                ReportEvent(
                    event.id,
                    event.sequence,
                    event.event_type,
                    event.active_seconds,
                    event.turn_id if event.turn_id in turns else None,
                    label,
                )
            )
    return tuple(items)


def _event_label(event: SimulationEvent, facts: dict[str, str]) -> str | None:
    details = dict(event.details)
    if event.event_type is EventType.STATE_CHANGED:
        metric = _METRICS.get(str(details.get("metric")))
        previous, current = details.get("previous"), details.get("current")
        if metric and type(previous) is int and type(current) is int:
            return f"{metric}: {previous} → {current}"
        return None
    if event.event_type is EventType.TURN_ANALYZED:
        return _QUESTIONS.get(str(details.get("question_kind")))
    label = _EVENT_LABELS.get(event.event_type)
    if label and event.event_type in {EventType.FACT_DISCOVERED, EventType.FACT_VOLUNTEERED}:
        name = facts.get(str(details.get("fact_key")))
        return f"{label}: {name}" if name else label
    return label
