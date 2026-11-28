"""Deterministic fake for analyzer and prospect ports; it never performs network I/O."""

import re
from collections import deque
from collections.abc import Mapping, Sequence

from app.simulations.domain.models import (
    AnalysisContext,
    FactProvenance,
    PainSpeaker,
    ProspectAct,
    ProspectContext,
    ProspectPlan,
    QuestionKind,
    TurnObservation,
)

_FACT = re.compile(r"\[fact:([a-zA-Z0-9_]+)]")
_ERROR = re.compile(r"\[error:([a-zA-Z0-9_]+)]")
_SECONDS = re.compile(r"\[seconds:(\d+)]")


class FakeLLMAdapter:
    """Scriptable fake that keeps agent contracts separate through two methods."""

    def __init__(
        self,
        *,
        observations: Mapping[str, TurnObservation] | None = None,
        plans: Sequence[ProspectPlan] = (),
    ) -> None:
        self._observations = dict(observations or {})
        self._plans = deque(plans)
        self.received_contexts: list[ProspectContext] = []

    async def analyze(self, text: str, context: AnalysisContext | None = None) -> TurnObservation:
        scripted = self._observations.get(text)
        if scripted is not None:
            return scripted
        facts = tuple(_FACT.findall(text))
        errors = tuple(_ERROR.findall(text))
        seconds = _SECONDS.search(text)
        normalized = text.casefold()
        is_question = "?" in text
        open_question = is_question and any(
            token in normalized
            for token in (
                "qué ",
                "que ",
                "cómo ",
                "como ",
                "cuál ",
                "cual ",
                "por qué",
                "por que",
                "cuéntame",
                "explica",
            )
        )
        meeting_requested = "[meeting]" in text or any(
            token in normalized
            for token in ("reunión", "reunion", "agend", "reservar una cita", "siguiente paso")
        )
        return TurnObservation(
            question_kind=(
                QuestionKind.OPEN
                if is_question and (facts or open_question)
                else QuestionKind.CLOSED
                if is_question
                else QuestionKind.NONE
            ),
            relevant_fact_keys=facts,
            pitch_attempted="[pitch]" in text or "te ofrezco" in normalized,
            meeting_requested=meeting_requested,
            addressed_objection=_tag(text, "objection"),
            error_codes=errors,
            pain_speaker=(
                PainSpeaker.PROSPECT
                if "[pain:prospect]" in text
                else PainSpeaker.SDR
                if "[pain:sdr]" in text
                else None
            ),
            elapsed_seconds=int(seconds.group(1)) if seconds else 0,
        )

    async def respond(self, context: ProspectContext) -> ProspectPlan:
        self.received_contexts.append(context)
        if self._plans:
            return self._plans.popleft()
        known = {item.key for item in context.state.known_facts}
        new_fact = next((item for item in context.available_facts if item.key not in known), None)
        if context.meeting_requested:
            accepted = context.state.trust >= 35 and context.state.interest >= 35
            return ProspectPlan(
                "De acuerdo, reservemos una reunión." if accepted else "Todavía no veo motivo.",
                ProspectAct.ACCEPT_MEETING if accepted else ProspectAct.REJECT_MEETING,
            )
        if context.active_objections:
            return ProspectPlan(
                "Antes prefiero que me envíes un correo.", ProspectAct.REQUEST_EMAIL
            )
        if new_fact is not None:
            return ProspectPlan(new_fact.description, reveal_fact_keys=(new_fact.key,))
        if any(
            item.provenance is FactProvenance.DISCOVERED_BY_QUESTION
            for item in context.state.known_facts
        ):
            return ProspectPlan("Sí, ese es el contexto. ¿Qué propones?")
        return ProspectPlan("Cuéntame brevemente el motivo de la llamada.")


def _tag(text: str, name: str) -> str | None:
    match = re.search(rf"\[{name}:([a-zA-Z0-9_]+)]", text)
    return match.group(1) if match else None
