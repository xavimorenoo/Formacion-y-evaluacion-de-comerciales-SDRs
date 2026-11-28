"""Bound HTTP bodies and socket traffic before routing or JSON decoding."""

import asyncio
import logging

from starlette.datastructures import Headers
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send
from starlette.websockets import WebSocketDisconnect

from app.shared.errors import DependencyUnavailable, InvalidInput, RateLimitExceeded
from app.shared.http.json import parse_json
from app.shared.security.rate_limits import RateGuard

MAX_BODY_BYTES = 1024 * 1024
MAX_SOCKET_TEXT_BYTES = 32 * 1024
BODY_READ_TIMEOUT_SECONDS = 10


class SecurityLimitsMiddleware:
    def __init__(
        self,
        app: ASGIApp,
        guard: RateGuard,
        http_limit: int,
        socket_connect_limit: int,
        socket_message_limit: int,
    ) -> None:
        self.app, self._guard = app, guard
        self._http, self._connect, self._message = (
            http_limit,
            socket_connect_limit,
            socket_message_limit,
        )

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] not in {"http", "websocket"} or not (
            scope["path"] == "/v1" or scope["path"].startswith("/v1/")
        ):
            await self.app(scope, receive, send)
            return
        # Only the ASGI peer is trusted here. Forwarded headers cannot choose a quota key.
        peer = scope.get("client")
        address = peer[0] if peer else "unknown"
        if scope["type"] == "websocket":
            await self._socket(scope, receive, send, address)
            return
        try:
            await self._guard.check("http", address, self._http)
            headers = Headers(scope=scope)
            length = headers.get("content-length")
            if length is not None and (not length.isascii() or not length.isdecimal()):
                await self._error(scope, receive, send, 400, "La longitud no es válida.")
                return
            if length is not None and (len(length) > 10 or int(length) > MAX_BODY_BYTES):
                await self._error(
                    scope, receive, send, 413, "La petición supera el tamaño permitido."
                )
                return
            content = bytearray()
            async with asyncio.timeout(BODY_READ_TIMEOUT_SECONDS):
                while True:
                    message = await receive()
                    if message["type"] == "http.disconnect":
                        return
                    chunk = message.get("body", b"")
                    if len(content) + len(chunk) > MAX_BODY_BYTES:
                        await self._error(
                            scope, receive, send, 413, "La petición supera el tamaño permitido."
                        )
                        return
                    content.extend(chunk)
                    if not message.get("more_body", False):
                        break
            media = headers.get("content-type", "").split(";", 1)[0].strip().lower()
            if (
                content
                and media != "application/json"
                and not (media.startswith("application/") and media.endswith("+json"))
            ):
                await self._error(scope, receive, send, 415, "Utiliza una petición JSON.")
                return
            if content:
                parse_json(bytes(content))
            replayed = False

            async def bounded_receive() -> Message:
                nonlocal replayed
                if not replayed:
                    replayed = True
                    return {"type": "http.request", "body": bytes(content), "more_body": False}
                return await receive()

        except RateLimitExceeded as error:
            await self._error(scope, receive, send, 429, str(error), error.retry_after)
            return
        except DependencyUnavailable:
            await self._error(scope, receive, send, 503, "El control de acceso no está disponible.")
            return
        except TimeoutError:
            await self._error(scope, receive, send, 408, "La petición ha agotado su tiempo.")
            return
        except InvalidInput:
            await self._error(scope, receive, send, 400, "El mensaje JSON no es válido.")
            return
        await self.app(scope, bounded_receive, send)

    async def _socket(self, scope: Scope, receive: Receive, send: Send, address: str) -> None:
        try:
            await self._guard.check("socket-connect", address, self._connect)
        except (RateLimitExceeded, DependencyUnavailable) as error:
            await send(
                {
                    "type": "websocket.close",
                    "code": 4429 if isinstance(error, RateLimitExceeded) else 1013,
                }
            )
            return
        closed = False

        async def bounded_receive() -> Message:
            nonlocal closed
            if closed:
                return {"type": "websocket.disconnect", "code": 1000}
            frame = await receive()
            if frame["type"] != "websocket.receive":
                return frame
            raw = frame.get("text")
            if raw is None:
                return frame  # Voice bounds binary chunks and aggregate size separately.
            code = 0
            if len(raw.encode("utf-8")) > MAX_SOCKET_TEXT_BYTES:
                code = 1009
            else:
                try:
                    await self._guard.check("socket-message", address, self._message)
                except RateLimitExceeded:
                    code = 4429
                except DependencyUnavailable:
                    code = 1013
            if code:
                closed = True
                await send({"type": "websocket.close", "code": code})
                return {"type": "websocket.disconnect", "code": code}
            return frame

        async def safe_send(message: Message) -> None:
            nonlocal closed
            if not closed:
                if not message["type"].startswith("websocket."):
                    raise RuntimeError("La respuesta de tiempo real no está disponible.")
                if message["type"] == "websocket.close":
                    closed = True
                await send(message)

        try:
            await self.app(scope, bounded_receive, safe_send)
        except WebSocketDisconnect:
            return
        except Exception:
            logging.getLogger("pein.security").error("websocket.request.failed")
            if not closed:
                await send(
                    {
                        "type": "websocket.close",
                        "code": 1011,
                        "reason": "El servicio no está disponible.",
                    }
                )

    @staticmethod
    async def _error(
        scope: Scope, receive: Receive, send: Send, code: int, detail: str, retry: int = 0
    ) -> None:
        headers = {"Cache-Control": "no-store"}
        if retry:
            headers["Retry-After"] = str(retry)
        await JSONResponse({"detail": detail}, status_code=code, headers=headers)(
            scope, receive, send
        )
