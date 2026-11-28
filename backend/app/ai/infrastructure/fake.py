"""Deterministic structured provider using the same reply schema as real transport."""

import json
from collections import deque
from collections.abc import Sequence

from app.ai.application.contracts import LLMRequest, LLMResult, TokenUsage
from app.ai.infrastructure.scenario_fixture import scenario_fixture
from app.shared.telemetry.ai import AIEvent, AIObserver, LoggingAIObserver, notify, references


class FakeStructuredLLMAdapter:
    def __init__(
        self,
        outputs: Sequence[dict[str, object]] = (),
        *,
        record_requests: bool = True,
        observer: AIObserver | None = None,
    ) -> None:
        self._outputs = deque(outputs)
        self.requests: list[LLMRequest] = []
        self._record = record_requests
        self._observer = observer or LoggingAIObserver()

    async def complete(self, request: LLMRequest) -> LLMResult:
        if self._record:
            self.requests.append(request)
        if self._outputs:
            output = self._outputs.popleft()
        elif request.operation in {"conversation_analysis", "post_call_evaluation"}:
            output = {"findings": []}
        elif request.operation == "capability_probe":
            output = {"supported": True}
        elif request.operation == "scenario_generation":
            output = scenario_fixture()
        else:
            context = json.loads(request.messages[-1].content)
            facts = context["available_facts"]
            new_fact = next(
                (
                    item
                    for item in facts
                    if not item["is_public"] and item["key"] not in context["known_fact_keys"]
                ),
                None,
            )
            state = context["state"]
            act = "RESPOND"
            if context["meeting_requested"]:
                act = (
                    "ACCEPT_MEETING"
                    if state["trust"] >= 35 and state["interest"] >= 35
                    else "REJECT_MEETING"
                )
            elif context["active_objections"]:
                act = "REQUEST_EMAIL"
            output = {
                "act": act,
                "bridge": "ACKNOWLEDGE" if new_fact else "OPENER",
                "facts": [{"key": new_fact["key"], "variant": 0}]
                if new_fact and act == "RESPOND"
                else [],
            }
        notify(
            self._observer,
            AIEvent(
                operation=request.operation,
                provider="fake",
                model="deterministic",
                status="success",
                prompt_name=request.prompt.name,
                prompt_version=request.prompt.version,
                prompt_hash=request.prompt.digest,
                latency_ms=0,
                **references(request.reference),
            ),
        )
        return LLMResult(output, "fake", "deterministic", TokenUsage(), 0, 1)
