"""No SDK, transport, credentials or scenario storage crosses this boundary."""

import hashlib
from dataclasses import dataclass
from typing import Literal, Protocol

from app.shared.errors import DependencyUnavailable


@dataclass(frozen=True, slots=True)
class Prompt:
    name: str
    version: int
    text: str

    @property
    def digest(self) -> str:
        return hashlib.sha256(self.text.encode()).hexdigest()


@dataclass(frozen=True, slots=True)
class Message:
    role: Literal["system", "user", "assistant"]
    content: str


@dataclass(frozen=True, slots=True)
class LLMRequest:
    operation: Literal[
        "prospect_reply",
        "capability_probe",
        "conversation_analysis",
        "post_call_evaluation",
        "scenario_generation",
    ]
    prompt: Prompt
    messages: tuple[Message, ...]
    schema: dict[str, object]
    max_output_tokens: int = 500
    timeout_seconds: float = 15
    reference: tuple[tuple[str, str], ...] = ()


@dataclass(frozen=True, slots=True)
class TokenUsage:
    input_tokens: int | None = None
    output_tokens: int | None = None
    cost: float | None = None
    currency: str | None = None


@dataclass(frozen=True, slots=True)
class LLMResult:
    data: dict[str, object]
    provider: str
    model: str
    usage: TokenUsage
    latency_ms: int
    attempts: int


class LLMFailure(DependencyUnavailable):
    def __init__(self, code: str) -> None:
        super().__init__(
            "No se ha podido obtener una respuesta válida. Puedes reintentar el turno."
        )
        self.code = code


class LLMPort(Protocol):
    async def complete(self, request: LLMRequest) -> LLMResult: ...
