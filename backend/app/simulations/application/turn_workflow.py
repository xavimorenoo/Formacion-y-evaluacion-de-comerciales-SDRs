"""Interactive provider I/O runs between, never inside, authenticated transactions."""

import asyncio
from collections.abc import Awaitable, Callable
from contextlib import AbstractAsyncContextManager, suppress
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from app.ai.application.contracts import LLMFailure
from app.shared.errors import (
    AccessDenied,
    AuthenticationRequired,
    Conflict,
    DependencyUnavailable,
    InvalidInput,
    RateLimitExceeded,
    ResourceNotFound,
)
from app.simulations.application.conversation_analyzer import HybridConversationAnalyzer
from app.simulations.application.live_prospect import PreparedVoiceProspect
from app.simulations.application.ports import (
    ConversationAnalyzer,
    ProspectAgent,
    TurnAttachmentPort,
)
from app.simulations.application.prospect_analysis import observe_prospect
from app.simulations.application.service import (
    ConfirmedVoiceContext,
    LiveVoiceHandoff,
    PreparedTurn,
    SimulationRunner,
    apply_observation,
)
from app.simulations.domain.engine import SimulationEngine
from app.simulations.domain.models import ProspectAct, ProspectPlan, SimulationReplay, TurnReceipt

VoiceDelivery = Callable[[str], Awaitable[bool]]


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
        *,
        deliver: VoiceDelivery | None = None,
        live_prospect: PreparedVoiceProspect | None = None,
        confirmed_replay: SimulationReplay | None = None,
    ) -> TurnReceipt:
        async with transaction() as session:
            prepared = await self.prepare_turn(
                session,
                organization_id,
                simulation_id,
                command_id,
                expected_revision,
                text,
                clock,
                voice_capture_id,
                continuous_voice=deliver is not None,
                confirmed_voice=(
                    ConfirmedVoiceContext(confirmed_replay, live_prospect.version)
                    if confirmed_replay is not None and live_prospect is not None
                    else None
                ),
            )
        return await self.resolve_turn(
            transaction,
            prepared,
            text,
            clock,
            voice_capture_id,
            deliver=deliver,
            live_prospect=live_prospect,
        )

    async def prepare_turn(
        self,
        session: TurnSession,
        organization_id: UUID,
        simulation_id: UUID,
        command_id: UUID,
        expected_revision: int,
        text: str,
        clock: Callable[[], datetime],
        voice_capture_id: UUID | None,
        *,
        continuous_voice: bool = False,
        confirmed_voice: ConfirmedVoiceContext | None = None,
    ) -> PreparedTurn | TurnReceipt:
        prepared = await session.runner.prepare_turn(
            session.actor,
            organization_id,
            simulation_id,
            command_id,
            expected_revision,
            text,
            clock(),
            self._timeout + (45 if continuous_voice else 5),
            continuous_voice=continuous_voice,
            confirmed_voice=confirmed_voice,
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
        return prepared

    async def prepare_live_turn(
        self,
        session: TurnSession,
        handoff: LiveVoiceHandoff,
        command_id: UUID,
        expected_revision: int,
        text: str,
        clock: Callable[[], datetime],
        confirmed_voice: ConfirmedVoiceContext,
    ) -> PreparedTurn:
        # A fresh capture was created from this locked handoff, never from a client ID.
        if session.attachments is None:
            raise DependencyUnavailable("La voz no está configurada. Continúa por texto.")
        return await session.runner.prepare_live_voice_turn(
            handoff,
            command_id,
            expected_revision,
            text,
            clock(),
            self._timeout + 45,
            confirmed_voice,
        )

    async def resolve_turn(
        self,
        transaction: Callable[[], AbstractAsyncContextManager[TurnSession]],
        prepared: PreparedTurn | TurnReceipt,
        text: str,
        clock: Callable[[], datetime],
        voice_capture_id: UUID | None,
        *,
        deliver: VoiceDelivery | None = None,
        live_prospect: PreparedVoiceProspect | None = None,
        on_prepared: Callable[[], Awaitable[None]] | None = None,
    ) -> TurnReceipt:
        if isinstance(prepared, TurnReceipt):
            return prepared
        try:
            if on_prepared is not None:
                await on_prepared()
            limit = prepared.version.difficulty.time_limit_seconds
            if limit is not None and prepared.pending.state.active_seconds >= limit:
                plan = ProspectPlan("El tiempo de la llamada ha finalizado.", ProspectAct.HANG_UP)
            else:
                async with asyncio.timeout(self._timeout):
                    if live_prospect is not None:
                        prepared, plan = await live_prospect.respond(prepared)
                        observation = prepared.pending.observation
                    else:
                        observation = await self._analyzer.analyze(text, prepared.analysis_context)
                        prepared = apply_observation(prepared, observation)
                        plan = await self._prospect.respond(prepared.pending.prospect_context)
                    plan = observe_prospect(plan, prepared.version, observation)
            delivered = True
            if deliver is not None and plan.text:
                # The engine validates all facts and evidence before anything can be heard.
                preview = SimulationEngine().complete_turn(
                    prepared.pending, prepared.version, plan, clock()
                )
                delivered = await deliver(preview.turns[-1].text)
            return await self._commit(
                transaction,
                prepared,
                plan,
                clock,
                voice_capture_id,
                playback_interrupted=not delivered,
            )
        except (DependencyUnavailable, InvalidInput, Conflict, TimeoutError) as error:
            if deliver is not None:
                await self._preserve_utterance(transaction, prepared, clock, voice_capture_id)
            else:
                async with transaction() as session:
                    await session.runner.abandon_turn(session.actor, prepared.lease, clock())
            if isinstance(error, TimeoutError):
                raise LLMFailure("timeout") from error
            raise
        except asyncio.CancelledError:
            if deliver is not None:
                await self._preserve_utterance(transaction, prepared, clock, voice_capture_id)
            raise

    async def _preserve_utterance(
        self,
        transaction: Callable[[], AbstractAsyncContextManager[TurnSession]],
        prepared: PreparedTurn,
        clock: Callable[[], datetime],
        capture: UUID | None,
    ) -> None:
        # A revoked session, conflicting commit or crash is bounded by the durable lease.
        with suppress(
            AccessDenied,
            AuthenticationRequired,
            Conflict,
            DependencyUnavailable,
            InvalidInput,
            RateLimitExceeded,
            ResourceNotFound,
        ):
            await self._commit(
                transaction,
                prepared,
                ProspectPlan("", ProspectAct.SILENCE),
                clock,
                capture,
                playback_interrupted=True,
            )

    @staticmethod
    async def _commit(
        transaction: Callable[[], AbstractAsyncContextManager[TurnSession]],
        prepared: PreparedTurn,
        plan: ProspectPlan,
        clock: Callable[[], datetime],
        capture: UUID | None,
        *,
        playback_interrupted: bool,
    ) -> TurnReceipt:
        lease = prepared.lease
        async with transaction() as session:
            receipt = await session.runner.accept_turn(
                session.actor, prepared, plan, clock(), playback_interrupted=playback_interrupted
            )
            if capture is not None:
                assert session.attachments is not None
                await session.attachments.validate(
                    lease.organization_id,
                    lease.simulation_id,
                    capture,
                    lease.command_id,
                    lease.expected_revision,
                )
                await session.attachments.attach(
                    lease.organization_id, lease.simulation_id, capture, lease.command_id
                )
            return receipt
