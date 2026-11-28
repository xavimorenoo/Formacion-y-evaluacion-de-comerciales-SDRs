"""Measure connection lifecycle and aggregate bytes; never inspect frame contents."""

import logging
from time import perf_counter

from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.shared.telemetry.context import activity_scope
from app.shared.telemetry.errors import ErrorReport, ErrorTracker
from app.shared.telemetry.metrics import Metrics


class SocketTelemetryMiddleware:
    def __init__(self, app: ASGIApp, metrics: Metrics, errors: ErrorTracker) -> None:
        self.app, self._metrics, self._errors = app, metrics, errors

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "websocket":
            await self.app(scope, receive, send)
            return
        started = perf_counter()
        accepted, code = False, 1006
        received = sent = received_bytes = sent_bytes = 0

        def size(message: Message) -> int:
            text, binary = message.get("text"), message.get("bytes")
            return len(text.encode("utf-8")) if text is not None else len(binary or b"")

        async def observed_receive() -> Message:
            nonlocal received, received_bytes, code
            message = await receive()
            if message["type"] == "websocket.receive":
                received += 1
                received_bytes += size(message)
            elif message["type"] == "websocket.disconnect":
                code = message.get("code", 1006)
            return message

        async def observed_send(message: Message) -> None:
            nonlocal accepted, sent, sent_bytes, code
            if message["type"] == "websocket.accept" and not accepted:
                accepted = True
                self._metrics.increment("ws_active")
            elif message["type"] == "websocket.send":
                sent += 1
                sent_bytes += size(message)
            elif message["type"] == "websocket.close":
                code = message.get("code", 1000)
            await send(message)

        with activity_scope() as activity:
            self._metrics.increment("ws_opened")
            try:
                await self.app(scope, observed_receive, observed_send)
            finally:
                elapsed = (perf_counter() - started) * 1000
                self._metrics.increment("ws_closed")
                self._metrics.increment("ws_active", -int(accepted))
                self._metrics.increment("ws_frames_received", received)
                self._metrics.increment("ws_frames_sent", sent)
                self._metrics.increment("ws_bytes_received", received_bytes)
                self._metrics.increment("ws_bytes_sent", sent_bytes)
                self._metrics.observe("ws_connection", elapsed)
                if code == 1011:
                    self._errors.capture(
                        ErrorReport("websocket", "server_failure", activity.correlation_id)
                    )
                logging.getLogger("pein.websocket").info(
                    "websocket.connection.closed",
                    extra={
                        "path": getattr(scope.get("route"), "path", "<unmatched>"),
                        "accepted": accepted,
                        "close_code": code,
                        "duration_ms": round(elapsed, 2),
                        "frames_received": received,
                        "frames_sent": sent,
                        "bytes_received": received_bytes,
                        "bytes_sent": sent_bytes,
                        "query_count": activity.queries.count,
                        "db_duration_ms": round(activity.queries.milliseconds, 2),
                    },
                )
