"""Conservative assertions about undiscovered scenario topics, without judging truth."""

import re

from app.scenarios.domain.models import ScenarioVersion
from app.simulations.domain.conversation_rules import current_intent, tokens, visible_text
from app.simulations.domain.models import QuestionKind, Simulation, TurnObservation

_ASSERTION = re.compile(
    r"\b(?:s[eé] que|te confirmo|os confirmo|ten[eé]is|tienes|hab[eé]is|has)\b[^.!?\n]{1,180}",
    re.I,
)
_QUALIFIED = re.compile(
    r"\b(?:creo|supongo|quiz[aá]s|puede|podr[ií]a|hip[oó]tesis|si|seg[uú]n|web|publicado)\b",
    re.I,
)


def unverified_assertion(
    text: str, observation: TurnObservation, before: Simulation, version: ScenarioVersion
) -> bool:
    if observation.question_kind is not QuestionKind.NONE:
        return False
    known = {fact.key for fact in before.state.known_facts}
    unknown_topics = [tokens(fact.name) for fact in version.facts if fact.key not in known]
    visible = visible_text(text)
    for match in _ASSERTION.finditer(visible):
        prefix = visible[max(0, match.start() - 100) : match.start()].split(".")[-1]
        if _QUALIFIED.search(prefix) or _QUALIFIED.search(match.group()):
            continue
        if not current_intent(text, match.start(), match.end()):
            continue
        words = tokens(match.group())
        if any(topic and topic & words for topic in unknown_topics):
            return True
    return False
