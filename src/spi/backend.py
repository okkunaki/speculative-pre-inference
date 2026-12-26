"""Types shared between the session and inference backends."""

from __future__ import annotations

from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Protocol

Message = dict[str, str]


@dataclass(frozen=True)
class Stats:
    cached_tokens: int = 0
    processed_tokens: int = 0
    prompt_ms: float = 0.0


@dataclass(frozen=True)
class Chunk:
    text: str
    stats: Stats | None = None


class Backend(Protocol):
    async def render(self, messages: list[Message]) -> str: ...

    async def prefill(self, prompt: str) -> Stats:
        """Evaluate the prompt into the KV cache without answering. Cancellable."""
        ...

    def generate(self, prompt: str, max_tokens: int) -> AsyncIterator[Chunk]: ...
