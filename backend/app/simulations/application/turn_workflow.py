"""Interactive provider I/O runs between, never inside, authenticated transactions."""

import asyncio
from collections.abc import Callable
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from app.ai.application.contracts import LLMFailure
from app.shared.errors import Conflict, DependencyUnavailable, InvalidInput
from app.simulations.application.conversation_analyzer import HybridConversationAnalyzer
from app.simulations.application.ports import (
    ConversationAnalyzer,
    ProspectAgent,
    TurnAttachmentPort,
)
from app.simulations.application.prospect_analysis import observe_prospect
from app.simulations.application.service import SimulationRunner, apply_observation
from app.simulations.domain.models import ProspectAct, ProspectPlan, TurnReceipt


@dataclass(frozen=True, slots=True)
class TurnSession:
    actor: UUID
    runner: SimulationRunner
    attachments: TurnAttachmentPort | None = None


class SimulationTurnWorkflow:
    def __init__(
        self,
        prospect: ProspectAgent,
        timeout_seconds: float = 15,
        analyzer: ConversationAnalyzer | None = None,
    ) -> None:
        self._prospect = prospect
        self._timeout = timeout_seconds
        self._analyzer = analyzer or HybridConversationAnalyzer()

    async def take_turn(
        self,
        transaction: Callable[[], AbstractAsyncContextManager[TurnSession]],
        organization_id: UUID,
        simulation_id: UUID,
        command_id: UUID,
        expected_revision: int,
        text: str,
        clock: Callable[[], datetime],
        voice_capture_id: UUID | None = None,
    ) -> TurnReceipt:
        async with transaction() as session:
            prepared = await session.runner.prepare_turn(
                session.actor,
                organization_id,
                simulation_id,
                command_id,
                expected_revision,
                text,
                clock(),
                self._timeout + 5,
            )
            if voice_capture_id is not None:
                if session.attachments is None:
                    raise DependencyUnavailable("La voz no está configurada. Continúa por texto.")
                await session.attachments.validate(
                    organization_id,
                    simulation_id,
                    voice_capture_id,
                    command_id,
                    expected_revision,
                    already_confirmed=isinstance(prepared, TurnReceipt),
                )
        if isinstance(prepared, TurnReceipt):
            return prepared
        try:
            limit = prepared.version.difficulty.time_limit_seconds
            if limit is not None and prepared.pending.state.active_seconds >= limit:
                plan = ProspectPlan("El tiempo de la llamada ha finalizado.", ProspectAct.HANG_UP)
            else:
                async with asyncio.timeout(self._timeout):
                    observation = await self._analyzer.analyze(text, prepared.analysis_context)
                    prepared = apply_observation(prepared, observation)
                    plan = await self._prospect.respond(prepared.pending.prospect_context)
                    plan = observe_prospect(plan, prepared.version, observation)
            async with transaction() as session:
                receipt = await session.runner.accept_turn(session.actor, prepared, plan, clock())
                if voice_capture_id is not None:
                    assert session.attachments is not None
                    await session.attachments.validate(
                        organization_id,
                        simulation_id,
                        voice_capture_id,
                        command_id,
                        expected_revision,
                    )
                    await session.attachments.attach(
                        organization_id, simulation_id, voice_capture_id, command_id
                    )
                return receipt
        except (DependencyUnavailable, InvalidInput, Conflict, TimeoutError) as error:
            async with transaction() as session:
                await session.runner.abandon_turn(session.actor, prepared.lease, clock())
            if isinstance(error, TimeoutError):
                raise LLMFailure("timeout") from error
            raise
        except asyncio.CancelledError:
            # A crash or revoked session is also recoverable through the bounded durable lease.
            raise
