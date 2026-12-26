"""Speculation Scheduler and State Manager for one turn of a chat."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import aclosing
from dataclasses import dataclass

from .backend import Backend, Chunk, Message
from .text import stable_prefix

log = logging.getLogger(__name__)

_SENTINEL = "<<SPI-USER-INPUT>>"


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
        self.backend = backend
        self.history = history
        self.config = config or Config()
        self.metrics = TurnMetrics()
        self._text = ""
        self._head: str | None = None
        self._sent: list[str] = []
        self._current: asyncio.Task | None = None
        self._tasks: set[asyncio.Task] = set()
        self._timer: asyncio.TimerHandle | None = None
        self._pending = False
        self._closed = False

    async def open(self) -> None:
        """Warm up the conversation context before anything is typed."""
        if self.config.enabled:
            self._launch()

    def on_input(self, text: str) -> None:
        """Record an edit. Returns immediately so input is never blocked by inference."""
        self._check_open()
        self._text = text
        if not self.config.enabled:
            return
        self._stop_timer()
        grown = len(text) - len(self._dispatched or "") >= self.config.growth_chars
        delay = 0 if grown else self.config.debounce_s
        self._timer = asyncio.get_running_loop().call_later(delay, self._launch)

    async def submit(self, text: str, max_tokens: int = 256) -> AsyncIterator[Chunk]:
        """Finalize the turn and stream the answer. The final request takes priority."""
        self._check_open()
        self._closed = True
        self._stop_timer()
        if self._busy() and text.startswith(self._dispatched):
            # The running prefill is part of the final prompt, so finishing it wastes nothing.
            await asyncio.wait([self._current])
        await self._cancel_all()
        self.metrics.invalidated = sum(not text.startswith(sent) for sent in self._sent)
        prompt = await self.backend.render(self._messages(text))
        async with aclosing(self.backend.generate(prompt, max_tokens)) as chunks:
            async for chunk in chunks:
                yield chunk

    async def close(self) -> None:
        self._closed = True
        self._stop_timer()
        await self._cancel_all()

    @property
    def _dispatched(self) -> str | None:
        return self._sent[-1] if self._sent else None

    def _check_open(self) -> None:
        if self._closed:
            raise RuntimeError("this turn is already submitted or closed")

    def _busy(self) -> bool:
        return self._current is not None and not self._current.done()

    def _messages(self, content: str) -> list[Message]:
        return [*self.history, {"role": "user", "content": content}]

    def _stop_timer(self) -> None:
        if self._timer:
            self._timer.cancel()

    def _launch(self) -> None:
        if self._closed:
            return
        target = stable_prefix(self._text, self.config.holdback)
        if target == self._dispatched:
            return
        if self.metrics.speculative_tokens >= self.config.max_speculative_tokens:
            return
        if self._busy():
            if target.startswith(self._dispatched):
                self._pending = True
                return
            self._current.cancel()
        self._pending = False
        self._sent.append(target)
        self.metrics.launched += 1
        self._current = asyncio.create_task(self._prefill(target))
        self._tasks.add(self._current)
        self._current.add_done_callback(self._on_done)

    def _on_done(self, task: asyncio.Task) -> None:
        self._tasks.discard(task)
        if task.cancelled():
            self.metrics.cancelled += 1
        if task is self._current and self._pending:
            self._launch()

    async def _prefill(self, text: str) -> None:
        try:
            stats = await self.backend.prefill(await self.render_head() + text)
        except Exception:
            # A failed speculation must never break the normal path.
            log.warning("speculative prefill failed", exc_info=True)
            self.metrics.failed += 1
            return
        self.metrics.completed += 1
        self.metrics.speculative_tokens += stats.processed_tokens

    async def render_head(self) -> str:
        """The prompt up to where the user's text goes."""
        if self._head is None:
            rendered = await self.backend.render(self._messages(_SENTINEL))
            head, found, _ = rendered.partition(_SENTINEL)
            if not found:
                raise ValueError("chat template does not keep the user content verbatim")
            self._head = head
        return self._head

    async def _cancel_all(self) -> None:
        tasks = list(self._tasks)
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.wait(tasks)
