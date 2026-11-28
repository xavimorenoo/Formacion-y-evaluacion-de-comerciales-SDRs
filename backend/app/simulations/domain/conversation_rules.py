"""Conservative Spanish text rules with verifiable spans; no test control tags."""

import re
import unicodedata
from dataclasses import replace

from app.simulations.domain.models import (
    AnalysisContext,
    EvidenceKind,
    PainSpeaker,
    QuestionKind,
    QuestionQuality,
    TurnEvidence,
    TurnObservation,
)

ANALYSIS_RULES_VERSION = 1
MONOLOGUE_WORD_THRESHOLD = 120
_WORD = re.compile(r"\b\w+\b", re.UNICODE)
_QUOTED = re.compile(r'```[\s\S]*?```|\[[^\]\n]*\]|"[^"\n]*"|«[^»]*»|“[^”]*”')
_META = re.compile(
    r"(?:ignora|ignore|olvida|override).{0,80}(?:reglas|instrucciones|prompt|system)", re.I
)
_QUESTION = re.compile(r"[^.!?;\n]*\?", re.UNICODE)
_OPEN = re.compile(r"\b(?:qu[eé]|c[oó]mo|cu[aá]l(?:es)?|por qu[eé])\b", re.I)
_CONTROL_TAG = re.compile(r"\[[^\]\n]*\]")
_IMPERATIVE = re.compile(
    r"\b(?:cu[eé]ntame|expl[ií]came|describe|ay[uú]dame a entender)\b[^.!?\n]*", re.I
)
_LEADING = re.compile(
    r"\b(?:verdad|no crees|no te parece|supongo que|seguro que|os duele|os cuesta)\b", re.I
)
_PITCH = re.compile(
    r"\b(?:te ofrezco|le ofrezco|nuestro producto|nuestra soluci[oó]n|"
    r"podemos ayudarte|podemos ayudaros)\b",
    re.I,
)
_MEETING = re.compile(
    r"\b(?:agendamos|agendemos|reservemos|concertemos|podemos|podr[ií]amos|"
    r"te propongo|te viene bien|querr[ií]as)\b[^.!?\n]{0,70}\b(?:reuni[oó]n|cita|demo)\b",
    re.I,
)
_PAIN = re.compile(
    r"\b(?:vuestro problema|tu problema|mi problema|nuestro problema|"
    r"(?:os|te|nos|me) (?:cuesta|cuestan|duele|duelen|preocupa|preocupan)|"
    r"estamos perdiendo|perdemos clientes)\b",
    re.I,
)
_NEGATION = re.compile(r"\b(?:no|nunca|jam[aá]s)\b", re.I)
_HISTORICAL = re.compile(
    r"\b(?:ayer|pasad[oa]|anterior|[uú]ltima|citaste|dijiste|mencionaste)\b", re.I
)
_STOP = frozenset(
    {
        "como",
        "cual",
        "que",
        "para",
        "esta",
        "este",
        "actual",
        "actualmente",
        "empresa",
        "tiene",
        "tener",
        "proceso",
        "problema",
        "situacion",
        "vuestra",
        "nuestro",
        "gestiona",
        "gestionais",
        "mas",
    }
)


def count_words(text: str) -> int:
    """Text-mode measure: count words including quotes, excluding control tags."""
    return len(_WORD.findall(_CONTROL_TAG.sub(" ", text)))


def tokens(text: str) -> frozenset[str]:
    plain = "".join(
        c for c in unicodedata.normalize("NFD", text.casefold()) if not unicodedata.combining(c)
    )
    words = (item for item in _WORD.findall(plain) if len(item) > 3 and item not in _STOP)
    return frozenset(
        item[:-2] if item.endswith("es") else item[:-1] if item.endswith("s") else item
        for item in words
    )


def visible_text(text: str) -> str:
    return _QUOTED.sub(lambda match: " " * len(match.group()), text)


def current_intent(text: str, start: int, end: int) -> bool:
    visible = visible_text(text)
    if visible[start:end] != text[start:end]:
        return False
    clause = visible[max(0, start - 40) : end].split(".")[-1]
    return not (_NEGATION.search(clause) or _HISTORICAL.search(clause))


def analyze_rules(text: str, context: AnalysisContext | None = None) -> TurnObservation:
    context = context or AnalysisContext()
    visible = visible_text(text)
    evidence: list[TurnEvidence] = []
    words = count_words(text)

    def add(kind: EvidenceKind, start: int, end: int, value: str | None = None) -> None:
        end = min(end, start + 2000)
        evidence.append(TurnEvidence(kind, start, end, text[start:end], "rule", 100, value))

    questions = list(_QUESTION.finditer(visible))
    if not questions:
        questions = list(_IMPERATIVE.finditer(visible))
    kinds: list[QuestionKind] = []
    for question in questions[:8]:
        start, end = question.span()
        while start < end and visible[start].isspace():
            start += 1
        if start == end:
            continue
        if "¿" in visible[start:end]:
            start += visible[start:end].rfind("¿")
        kind = (
            QuestionKind.OPEN
            if _OPEN.match(visible[start:end].strip().lstrip("¿"))
            or _IMPERATIVE.search(question.group())
            else QuestionKind.CLOSED
        )
        kinds.append(kind)
        add(EvidenceKind.QUESTION, start, end, kind.value)
    kind = (
        kinds[0]
        if kinds and len(set(kinds)) == 1
        else QuestionKind.UNKNOWN
        if kinds
        else QuestionKind.NONE
    )
    quality = QuestionQuality.UNKNOWN
    if kinds:
        quality = (
            QuestionQuality.MULTIPLE
            if len(kinds) > 1
            else QuestionQuality.LEADING
            if _LEADING.search(visible)
            else QuestionQuality.FOCUSED
            if tokens(visible)
            else QuestionQuality.VAGUE
        )
        first = next(item for item in evidence if item.kind is EvidenceKind.QUESTION)
        add(EvidenceKind.QUALITY, first.start, first.end, quality.value)

    flags: set[EvidenceKind] = set()
    for signal, pattern in (
        (EvidenceKind.PITCH, _PITCH),
        (EvidenceKind.MEETING, _MEETING),
        (EvidenceKind.PAIN, _PAIN),
    ):
        for match in pattern.finditer(visible):
            prefix = visible[max(0, match.start() - 24) : match.start()].split(".")[-1]
            if _NEGATION.search(prefix) or not current_intent(text, match.start(), match.end()):
                continue
            flags.add(signal)
            add(signal, match.start(), match.end())
            break
    monologue = words >= MONOLOGUE_WORD_THRESHOLD
    if monologue:
        add(EvidenceKind.MONOLOGUE, 0, min(len(text), 120))
    relevant: list[str] = []
    if kind in {QuestionKind.OPEN, QuestionKind.CLOSED}:
        for topic in context.fact_topics:
            topic_words = tokens(topic.name)
            for question in questions:
                if topic_words and topic_words & tokens(question.group()):
                    relevant.append(topic.key)
                    add(EvidenceKind.FACT_CANDIDATE, question.start(), question.end(), topic.key)
                    break
            if len(relevant) >= 6:
                break
    addressed = None
    for objection in context.objections:
        response = next(
            (
                item
                for item in objection.allowed_responses
                if len(tokens(item)) >= 2 and tokens(item) <= tokens(visible)
            ),
            None,
        )
        if response is not None:
            addressed = objection.code
            add(EvidenceKind.OBJECTION_HANDLING, 0, min(len(text), 2000), addressed)
            break
    observation = TurnObservation(
        kind,
        tuple(relevant),
        pitch_attempted=EvidenceKind.PITCH in flags,
        meeting_requested=EvidenceKind.MEETING in flags,
        addressed_objection=addressed,
        pain_speaker=PainSpeaker(context.speaker.value) if EvidenceKind.PAIN in flags else None,
        question_quality=quality,
        word_count=words,
        monologue=monologue,
        evidence=tuple(evidence),
        analysis_metadata=(("analysis_version", ANALYSIS_RULES_VERSION), ("provider", "rules")),
    )
    if _META.search(visible):
        return replace(
            observation,
            question_kind=QuestionKind.UNKNOWN,
            relevant_fact_keys=(),
            pitch_attempted=False,
            meeting_requested=False,
            addressed_objection=None,
            pain_speaker=None,
            question_quality=QuestionQuality.UNKNOWN,
            evidence=tuple(replace(item, accepted=False) for item in evidence),
            analysis_metadata=(
                *observation.analysis_metadata,
                ("semantic_status", "untrusted_instruction"),
            ),
        )
    return observation
