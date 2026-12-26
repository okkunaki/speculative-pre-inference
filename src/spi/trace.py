from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Event:
    t: float
    text: str


@dataclass(frozen=True)
class Trace:
    name: str
    description: str
    events: list[Event]
    submit_at: float

    @property
    def final_text(self) -> str:
        return self.events[-1].text if self.events else ""


def synthetic_code(functions: int) -> str:
    raise NotImplementedError


def build(spec: dict) -> Trace:
    raise NotImplementedError


def load(path: Path) -> Trace:
    raise NotImplementedError
