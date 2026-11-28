"""Decode bounded text frames without leaking malformed JSON as server errors."""

from starlette.websockets import WebSocket, WebSocketDisconnect

from app.shared.errors import InvalidInput
from app.shared.http.json import parse_json
from app.shared.http.security import MAX_SOCKET_TEXT_BYTES


async def receive_json(websocket: WebSocket, max_bytes: int = MAX_SOCKET_TEXT_BYTES) -> object:
    frame = await websocket.receive()
    if frame["type"] == "websocket.disconnect":
        raise WebSocketDisconnect(frame.get("code", 1000))
    raw = frame.get("text")
    if not isinstance(raw, str) or len(raw.encode("utf-8")) > max_bytes:
        raise InvalidInput("El mensaje no es válido.")
    return parse_json(raw)
