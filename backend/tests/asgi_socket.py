"""Exercise real ASGI websocket routes without a second HTTP client dependency."""

import asyncio
import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI
from starlette.types import Message, Scope
from starlette.websockets import WebSocketDisconnect


class Socket:
    def __init__(self, incoming: asyncio.Queue[Message], outgoing: asyncio.Queue[Message]) -> None:
        self.incoming, self.outgoing = incoming, outgoing

    async def send_json(self, value: object) -> None:
        await self.incoming.put({"type": "websocket.receive", "text": json.dumps(value)})

    async def send_bytes(self, value: bytes) -> None:
        await self.incoming.put({"type": "websocket.receive", "bytes": value})

    async def receive_json(self) -> dict[str, Any]:
        frame = await asyncio.wait_for(self.outgoing.get(), 15)
        if frame["type"] == "websocket.close":
            raise WebSocketDisconnect(frame.get("code", 1000))
        return dict(json.loads(frame["text"]))


@asynccontextmanager
async def websocket(app: FastAPI, path: str, origin: str) -> AsyncIterator[Socket]:
    incoming: asyncio.Queue[Message] = asyncio.Queue()
    outgoing: asyncio.Queue[Message] = asyncio.Queue()
    scope: Scope = {
        "type": "websocket",
        "asgi": {"version": "3.0", "spec_version": "2.4"},
        "scheme": "ws",
        "path": path,
        "raw_path": path.encode(),
        "query_string": b"",
        "headers": [(b"origin", origin.encode())],
        "client": ("127.0.0.1", 12345),
        "server": ("127.0.0.1", 8000),
        "root_path": "",
        "subprotocols": [],
    }
    await incoming.put({"type": "websocket.connect"})
    task = asyncio.create_task(app(scope, incoming.get, outgoing.put))
    try:
        response = await asyncio.wait_for(outgoing.get(), 10)
        if response["type"] != "websocket.accept":
            raise WebSocketDisconnect(response.get("code", 1000))
        yield Socket(incoming, outgoing)
    finally:
        await incoming.put({"type": "websocket.disconnect", "code": 1000})
        try:
            await asyncio.wait_for(task, 3)
        except TimeoutError:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
