"""Bounded OpenAI-compatible embeddings for the optional voice selector."""

import json
import math
from collections.abc import Sequence

import httpx

from app.ai.application.contracts import LLMFailure

MAX_VOICE_PROTOTYPES = 40
EMBEDDING_DIMENSION = 384
_MAX_RESPONSE_BYTES = 1024 * 1024


class OpenAICompatibleVoiceEmbeddings:
    def __init__(self, client: httpx.AsyncClient, base_url: str, model: str) -> None:
        self._client = client
        self._url = f"{base_url}/embeddings"
        self._model = model

    async def embed(self, inputs: Sequence[str]) -> tuple[tuple[float, ...], ...]:
        if not 1 <= len(inputs) <= MAX_VOICE_PROTOTYPES or any(
            not text or len(text) > 2000 for text in inputs
        ):
            raise LLMFailure("invalid_voice_embeddings_input")
        try:
            async with self._client.stream(
                "POST",
                self._url,
                json={"model": self._model, "input": list(inputs), "encoding_format": "float"},
                timeout=15,
            ) as response:
                response.raise_for_status()
                body = bytearray()
                async for chunk in response.aiter_bytes(chunk_size=16_384):
                    if len(body) + len(chunk) > _MAX_RESPONSE_BYTES:
                        raise ValueError("Oversized embedding response")
                    body.extend(chunk)
            return _embeddings(json.loads(body), len(inputs))
        except (httpx.HTTPError, ValueError, OverflowError) as error:
            raise LLMFailure("voice_embeddings_unavailable") from error


def _embeddings(payload: object, size: int) -> tuple[tuple[float, ...], ...]:
    rows = payload.get("data") if isinstance(payload, dict) else None
    if not isinstance(rows, list) or len(rows) != size:
        raise ValueError("Invalid embedding count")
    vectors: dict[int, tuple[float, ...]] = {}
    for row in rows:
        index = row.get("index") if isinstance(row, dict) else None
        values = row.get("embedding") if isinstance(row, dict) else None
        if (
            type(index) is not int
            or not 0 <= index < size
            or index in vectors
            or not isinstance(values, list)
            or len(values) != EMBEDDING_DIMENSION
            or any(type(value) not in {int, float} or not math.isfinite(value) for value in values)
        ):
            raise ValueError("Invalid embedding")
        norm = math.hypot(*values)
        if not math.isfinite(norm) or norm <= 0:
            raise ValueError("Invalid embedding norm")
        vectors[index] = tuple(value / norm for value in values)
    return tuple(vectors[index] for index in range(size))
