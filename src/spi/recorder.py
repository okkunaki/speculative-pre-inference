"""Record what a user does to the input box, as traces the benchmark can replay."""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from datetime import datetime
from pathlib import Path


class Recorder:
    def __init__(
        self, directory: Path, clock: Callable[[], float] = time.monotonic, max_gap: float = 60.0
    ):
        self.directory = directory
        self.clock = clock
        self.max_gap = max_gap
        self._events: list[tuple[float, str]] = []
        self._last = 0.0

    def input(self, text: str) -> None:
        if not self._events:
            if text.strip():
                self._events.append((0.0, text))
                self._last = self.clock()
        elif text != self._events[-1][1]:
            self._events.append((self._elapsed(), text))
            self._last = self.clock()

    def submit(self, text: str) -> Path:
        """Write the finished turn and start over."""
        if not self._events:
            self._events, self._last = [(0.0, text)], self.clock()
        submit_at = self._elapsed()
        if self._events[-1][1] != text:
            self._events.append((submit_at, text))
        path = self._write(submit_at)
        self._events = []
        return path

    def _elapsed(self) -> float:
        """Trace time now, with long idle periods shortened."""
        gap = min(self.clock() - self._last, self.max_gap)
        return round(self._events[-1][0] + gap, 3)

    def _write(self, submit_at: float) -> Path:
        self.directory.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        number = 1
        while (path := self.directory / f"rec-{stamp}-{number:02d}.json").exists():
            number += 1
        trace = {
            "name": path.stem,
            "description": "recorded from the web chat",
            "events": self._events,
            "submit_at": submit_at,
        }
        path.write_text(json.dumps(trace, ensure_ascii=False))
        return path
