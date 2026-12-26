"""Inference Adapter: the only module that knows about llama-server."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator

import httpx

from .backend import Chunk, Message, Stats


def _stats(timings: dict) -> Stats:
    return Stats(
        cached_tokens=timings.get("cache_n", 0),
        processed_tokens=timings.get("prompt_n", 0),
        prompt_ms=timings.get("prompt_ms", 0.0),
    )


class LlamaServerBackend:
    def __init__(
        self,
        base_url: str = "http://127.0.0.1:8089",
        slot: int = 0,
        transport: httpx.AsyncBaseTransport | None = None,
    ):
        self._client = httpx.AsyncClient(
            base_url=base_url, transport=transport, timeout=httpx.Timeout(600, connect=5)
        )
        self._slot = slot

    async def model_name(self) -> str:
        response = await self._client.get("/v1/models")
        response.raise_for_status()
        return response.json()["data"][0]["id"]

    async def processed_total(self) -> int:
        """Prompt tokens evaluated since startup, including cancelled requests."""
        response = await self._client.get("/metrics")
        response.raise_for_status()
        for line in response.text.splitlines():
            name, _, value = line.partition(" ")
            if name == "llamacpp:prompt_tokens_total":
                return int(float(value))
        raise RuntimeError("llama-server must be started with --metrics")

    async def render(self, messages: list[Message]) -> str:
        response = await self._client.post("/apply-template", json={"messages": messages})
        response.raise_for_status()
        return response.json()["prompt"]

    async def prefill(self, prompt: str) -> Stats:
        # Cancelling the task closes the connection, which makes llama-server drop the job.
        response = await self._client.post("/completion", json=self._payload(prompt, 0))
        response.raise_for_status()
        return _stats(response.json().get("timings", {}))

    async def generate(self, prompt: str, max_tokens: int) -> AsyncIterator[Chunk]:
        payload = self._payload(prompt, max_tokens) | {"stream": True, "temperature": 0, "seed": 0}
        async with self._client.stream("POST", "/completion", json=payload) as response:
            response.raise_for_status()
            async for line in response.aiter_lines():
                if not line.startswith("data: "):
                    continue
                event = json.loads(line.removeprefix("data: "))
                if "error" in event:
                    raise RuntimeError(event["error"].get("message", event["error"]))
                stats = _stats(event.get("timings", {})) if event.get("stop") else None
                yield Chunk(event.get("content", ""), stats)

    async def close(self) -> None:
        await self._client.aclose()

    def _payload(self, prompt: str, max_tokens: int) -> dict:
        return {
            "prompt": prompt,
            "n_predict": max_tokens,
            "cache_prompt": True,
            "id_slot": self._slot,
        }
