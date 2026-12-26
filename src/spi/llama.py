"""Inference Adapter: the only module that knows about llama-server."""

from __future__ import annotations

from collections.abc import AsyncIterator

import httpx

from .backend import Chunk, Message, Stats


class LlamaServerBackend:
    def __init__(
        self,
        base_url: str = "http://127.0.0.1:8089",
        slot: int = 0,
        transport: httpx.AsyncBaseTransport | None = None,
    ):
        pass

    async def model_name(self) -> str:
        raise NotImplementedError

    async def render(self, messages: list[Message]) -> str:
        raise NotImplementedError

    async def prefill(self, prompt: str) -> Stats:
        raise NotImplementedError

    async def generate(self, prompt: str, max_tokens: int) -> AsyncIterator[Chunk]:
        raise NotImplementedError
        yield

    async def close(self) -> None:
        raise NotImplementedError
