"""Speculation Scheduler and State Manager for one turn of a chat."""

from __future__ import annotations

from collections.abc import AsyncIterator
from dataclasses import dataclass

from .backend import Backend, Chunk, Message


@dataclass(frozen=True)
class Config:
    enabled: bool = True
    debounce_s: float = 0.3
    growth_chars: int = 400
    holdback: int = 8
    max_speculative_tokens: int = 200_000


@dataclass
class TurnMetrics:
    launched: int = 0
    completed: int = 0
    cancelled: int = 0
    failed: int = 0
    invalidated: int = 0
    speculative_tokens: int = 0


class Session:
    def __init__(self, backend: Backend, history: list[Message], config: Config | None = None):
        self.metrics = TurnMetrics()

    async def open(self) -> None:
        raise NotImplementedError

    def on_input(self, text: str) -> None:
        raise NotImplementedError

    async def submit(self, text: str, max_tokens: int = 256) -> AsyncIterator[Chunk]:
        raise NotImplementedError
        yield

    async def close(self) -> None:
        raise NotImplementedError
