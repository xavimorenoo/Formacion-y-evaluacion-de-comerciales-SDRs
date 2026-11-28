"""Request correlation and safe access logging at the ASGI boundary."""

import asyncio
import logging
from time import perf_counter
from uuid import UUID, uuid4

from starlette.datastructures import MutableHeaders
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.shared.telemetry.context import activity_scope, current_activity
from app.shared.telemetry.errors import ErrorReport, ErrorTracker, LoggingErrorTracker
from app.shared.telemetry.metrics import Metrics


class RequestContextMiddleware:
    def __init__(
        self, app: ASGIApp, metrics: Metrics | None = None, errors: ErrorTracker | None = None
    ) -> None:
        self.app = app
        self._metrics, self._errors = metrics, errors or LoggingErrorTracker()
        self._logger = logging.getLogger("pein.http")

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        raw_id = dict(scope["headers"]).get(b"x-request-id", b"").decode("ascii", errors="replace")
        try:
            request_id = str(UUID(raw_id))
        except ValueError:
            request_id = str(uuid4())

        with activity_scope(correlation_id=UUID(request_id)):
            await self._http(scope, receive, send, request_id)

    async def _http(self, scope: Scope, receive: Receive, send: Send, request_id: str) -> None:

        started = perf_counter()
        status_code = 500
        response_started = False
        client_disconnected = False

        async def observed_receive() -> Message:
            nonlocal client_disconnected
            message = await receive()
            if message["type"] == "http.disconnect":
                client_disconnected = True
            return message

        async def send_with_context(message: Message) -> None:
            nonlocal status_code, response_started
            if message["type"] == "http.response.start":
                response_started = True
                status_code = message["status"]
                MutableHeaders(scope=message)["X-Request-ID"] = request_id
                MutableHeaders(scope=message)["X-Content-Type-Options"] = "nosniff"
                MutableHeaders(scope=message)["Referrer-Policy"] = "no-referrer"
                if scope["path"].startswith("/v1/"):
                    MutableHeaders(scope=message)["Cache-Control"] = "no-store"
            await send(message)

        try:
            await self.app(scope, observed_receive, send_with_context)
        except asyncio.CancelledError:
            status_code = 499
            raise
        except Exception:
            # No exception text/tracebacks: upstream errors may contain credentials or SQL values.
            self._logger.error("http.request.failed", extra={"request_id": request_id})
            if response_started:
                raise RuntimeError("La respuesta se ha interrumpido.") from None
            await JSONResponse(
                {"detail": "No se ha podido completar la operación."},
                status_code=500,
                headers={"Cache-Control": "no-store"},
            )(scope, receive, send_with_context)
        finally:
            if client_disconnected and not response_started:
                status_code = 499
            elapsed = (perf_counter() - started) * 1000
            activity = current_activity.get()
            if self._metrics:
                self._metrics.increment("http_requests")
                self._metrics.observe("http_request", elapsed)
                if status_code >= 500:
                    self._metrics.increment("http_server_errors")
            if status_code >= 500:
                self._errors.capture(ErrorReport("http", "server_failure", UUID(request_id)))
            self._logger.info(
                "http.request.completed",
                extra={
                    "request_id": request_id,
                    "method": scope["method"],
                    "path": getattr(scope.get("route"), "path", "<unmatched>"),
                    "status_code": status_code,
                    "duration_ms": round(elapsed, 2),
                    "query_count": activity.queries.count if activity else 0,
                    "db_duration_ms": round(activity.queries.milliseconds, 2) if activity else 0,
                },
            )
