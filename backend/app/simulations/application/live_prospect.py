"""Select a sealed Spanish voice reply using one transcript embedding."""

import math
import re
from collections.abc import Sequence
from dataclasses import dataclass, replace
from typing import Protocol

from app.ai.application.contracts import LLMFailure
from app.scenarios.domain.models import AllowedDisclosure, ScenarioVersion
from app.simulations.application.prospect import (
    Bridge,
    FactSelection,
    ProspectReplyPlan,
    render_plan,
)
from app.simulations.application.service import PreparedTurn, apply_observation
from app.simulations.domain.conversation_rules import analyze_rules, current_intent
from app.simulations.domain.models import (
    AvailableFact,
    EvidenceKind,
    PainSpeaker,
    ProspectAct,
    ProspectContext,
    ProspectPlan,
    ProspectState,
    QuestionKind,
    QuestionQuality,
    Speaker,
    TurnEvidence,
    TurnObservation,
)


class VoiceEmbeddings(Protocol):
    async def embed(self, inputs: Sequence[str]) -> tuple[tuple[float, ...], ...]: ...


# The E5 prefixes describe the retrieval roles in every language.
_INTENTS = {
    "identity": "Preguntar por la identidad, cargo o responsabilidad del interlocutor.",
    "opener": "Saludar, presentarse y explicar el motivo de la llamada comercial.",
    "pitch": "Presentar un producto, una oferta, una solución o sus ventajas.",
    "acknowledgment": "Agradecer la información o confirmar que se ha comprendido.",
}
_INTENT_REPLIES = {
    "opener": "Te escucho. Cuéntame qué te trae por aquí.",
    "pitch": "Antes de entrar en la solución, ¿qué quieres entender de cómo trabajamos?",
    "acknowledgment": "De acuerdo. ¿Hay algo más que quieras aclarar?",
}
_CLARIFICATIONS = (
    "¿A qué parte de nuestro trabajo te refieres?",
    "¿Puedes concretar un poco más lo que quieres saber?",
)
_HANG_UP = "Voy a terminar la llamada."
_REJECT = "Todavía no veo motivo para una reunión."
_ACCEPT = "De acuerdo, reservemos una reunión."
_GOODBYE = re.compile(r"\b(?:hasta luego|hasta pronto|me despido|cuelgo)\b", re.I)
_MAX_TOPICS = 32
_MAX_PREWARM_PUBLIC_FACTS = 2
_MAX_PREWARM_FACT_LENGTH = 150
_MIN_SIMILARITY = 0.72
_MIN_MARGIN = 0.015


@dataclass(frozen=True, slots=True)
class _Prototype:
    key: str
    phrase: str
    fact: bool = False


class VoiceProspectSelector:
    def __init__(self, embeddings: VoiceEmbeddings) -> None:
        self._embeddings = embeddings

    async def prepare(self, version: ScenarioVersion) -> "PreparedVoiceProspect":
        facts = tuple(
            fact
            for fact in version.facts
            if fact.allowed_disclosure is not AllowedDisclosure.NEVER_DURING_CALL
        )[:_MAX_TOPICS]
        prototypes = (
            *(_Prototype(key, text) for key, text in _INTENTS.items()),
            *(
                _Prototype(fact.key, f"Pregunta sobre {fact.name}. Tema: {fact.category}.", True)
                for fact in facts
            ),
        )
        vectors = await self._embeddings.embed(
            tuple(f"passage: {prototype.phrase}" for prototype in prototypes)
        )
        return PreparedVoiceProspect(
            self._embeddings, version, tuple(zip(prototypes, vectors, strict=True))
        )


@dataclass(frozen=True, slots=True)
class PreparedVoiceProspect:
    embeddings: VoiceEmbeddings
    version: ScenarioVersion
    prototypes: tuple[tuple[_Prototype, tuple[float, ...]], ...]

    def prewarm_phrases(self) -> tuple[str, ...]:
        return (
            self._identity_reply(),
            _INTENT_REPLIES["opener"],
            *_CLARIFICATIONS,
        )

    def optional_prewarm_phrases(self) -> tuple[str, ...]:
        public = tuple(
            AvailableFact(fact.id, fact.key, fact.name, fact.description, is_public=True)
            for fact in self.version.facts
            if fact.is_public
            and fact.allowed_disclosure is AllowedDisclosure.PUBLIC
            and len(fact.description) <= _MAX_PREWARM_FACT_LENGTH
        )[:_MAX_PREWARM_PUBLIC_FACTS]
        # This context authorizes public phrases for the call's audio cache only.
        # A live reply still needs the actual turn's engine-approved context.
        context = ProspectContext(
            public_brief=self.version.public_brief,
            persona=self.version.persona,
            state=ProspectState(interest=0, trust=0, patience=0, irritation=0, engagement=0),
            available_facts=public,
            active_objections=(),
            meeting_requested=False,
            seed=0,
        )
        return (
            *(_fact_reply(fact.key, context).text for fact in public),
            _INTENT_REPLIES["pitch"],
            _INTENT_REPLIES["acknowledgment"],
        )

    def _identity_reply(self) -> str:
        brief = self.version.public_brief
        phrase = f"Soy {brief.prospect_name}, {brief.prospect_role}. ¿En qué te puedo ayudar?"
        return phrase if len(phrase) <= 150 else "Sí, soy yo. ¿En qué te puedo ayudar?"

    async def respond(self, prepared: PreparedTurn) -> tuple[PreparedTurn, ProspectPlan]:
        if (
            self.version.organization_id != prepared.version.organization_id
            or self.version.id != prepared.version.id
        ):
            raise LLMFailure("voice_scenario_mismatch")
        text = prepared.pending.sdr_turn.text
        observation = analyze_rules(text, prepared.analysis_context)
        # One HTTP request for the live transcript. Other signals are local and deterministic.
        (query,) = await self.embeddings.embed((f"query: {text[:1900]}",))
        proposal = self._candidate(query, prepared, observation)
        if proposal is not None and proposal.fact:
            observation = _with_topic(text, observation, proposal.key)
        prepared = apply_observation(prepared, observation)
        return prepared, self._plan(prepared, proposal)

    def _candidate(
        self, query: tuple[float, ...], prepared: PreparedTurn, observation: TurnObservation
    ) -> _Prototype | None:
        if dict(observation.analysis_metadata).get("semantic_status") == "untrusted_instruction":
            return None
        topics = {topic.key for topic in prepared.analysis_context.fact_topics}
        scored = sorted(
            (
                (math.fsum(a * b for a, b in zip(query, vector, strict=True)), prototype)
                for prototype, vector in self.prototypes
                if not prototype.fact or prototype.key in topics
            ),
            key=lambda item: item[0],
            reverse=True,
        )
        score, candidate = scored[0]
        if score < _MIN_SIMILARITY or score - scored[1][0] < _MIN_MARGIN:
            return None
        return candidate

    def _plan(self, prepared: PreparedTurn, proposal: _Prototype | None) -> ProspectPlan:
        pending = prepared.pending
        context = pending.prospect_context
        state = context.state
        last_reply = next(
            (
                message.text
                for message in reversed(context.conversation)
                if message.speaker is Speaker.PROSPECT
            ),
            None,
        )
        goodbye = _GOODBYE.search(pending.sdr_turn.text)
        if (
            state.patience <= 10
            or state.irritation >= 90
            or (
                goodbye is not None
                and current_intent(pending.sdr_turn.text, goodbye.start(), goodbye.end())
            )
        ):
            return ProspectPlan(_HANG_UP, ProspectAct.HANG_UP)
        if context.meeting_requested:
            accept = (
                state.trust >= 55
                and state.interest >= 55
                and state.pain_speaker is PainSpeaker.PROSPECT
            )
            return ProspectPlan(
                _ACCEPT if accept else _REJECT,
                ProspectAct.ACCEPT_MEETING if accept else ProspectAct.REJECT_MEETING,
            )
        relevant = pending.observation.relevant_fact_keys
        objections = sorted(self.version.objections, key=lambda item: (-item.priority, item.code))
        for objection in objections:
            if (
                objection.code in context.active_objections
                and objection.statement != last_reply
                and (objection.code not in prepared.base.state.active_objections or not relevant)
            ):
                return ProspectPlan(objection.statement)
        known = {fact.key for fact in state.known_facts}
        available = {fact.key for fact in context.available_facts}
        choices = sorted(
            available.intersection(relevant),
            key=lambda key: (
                key in known,
                proposal is None or proposal.key != key,
                relevant.index(key),
            ),
        )
        if choices:
            rendered = _fact_reply(choices[0], context)
            if rendered.text != last_reply:
                return rendered
        if proposal is not None and not proposal.fact:
            reply = (
                self._identity_reply()
                if proposal.key == "identity"
                else _INTENT_REPLIES[proposal.key]
            )
            if reply != last_reply and (
                proposal.key == "identity" or pending.observation.question_kind is QuestionKind.NONE
            ):
                return ProspectPlan(reply)
        return ProspectPlan(_CLARIFICATIONS[int(last_reply == _CLARIFICATIONS[0])])


def _fact_reply(key: str, context: ProspectContext) -> ProspectPlan:
    return render_plan(
        ProspectReplyPlan(
            act=ProspectAct.RESPOND,
            bridge=Bridge.ACKNOWLEDGE,
            facts=[FactSelection(key=key, variant=0)],
        ),
        context,
    )


def _with_topic(text: str, observation: TurnObservation, key: str) -> TurnObservation:
    if (
        key in observation.relevant_fact_keys
        or observation.question_kind not in {QuestionKind.OPEN, QuestionKind.CLOSED}
        or observation.question_quality in {QuestionQuality.LEADING, QuestionQuality.MULTIPLE}
    ):
        return observation
    question = next(
        (
            item
            for item in observation.evidence
            if item.kind is EvidenceKind.QUESTION and current_intent(text, item.start, item.end)
        ),
        None,
    )
    if question is None:
        return observation
    evidence = TurnEvidence(
        EvidenceKind.FACT_CANDIDATE,
        question.start,
        question.end,
        question.quote,
        "semantic",
        80,
        key,
    )
    return replace(
        observation,
        relevant_fact_keys=(*observation.relevant_fact_keys, key),
        evidence=(*observation.evidence, evidence),
    )
