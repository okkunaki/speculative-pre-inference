from __future__ import annotations

import time
from collections.abc import Callable
from pathlib import Path


class Recorder:
    def __init__(
        self, directory: Path, clock: Callable[[], float] = time.monotonic, max_gap: float = 60.0
    ):
        pass

    def input(self, text: str) -> None:
        raise NotImplementedError

    def submit(self, text: str) -> Path:
        raise NotImplementedError
