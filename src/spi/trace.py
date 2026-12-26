"""Input traces: what a user did to the input box, and when."""

from __future__ import annotations

import json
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
    return "".join(
        f"def handler_{i}(request, retries={i % 5}):\n"
        f'    """Process requests of type {i}."""\n'
        f"    return request.payload * {i} + retries\n\n"
        for i in range(functions)
    )


def _recorded(spec: dict) -> Trace:
    events = [Event(t, text) for t, text in spec["events"]]
    times = [0, *(event.t for event in events), spec["submit_at"]]
    if not events or times != sorted(times):
        raise ValueError("events must be non-empty, in time order and before submit_at")
    return Trace(spec["name"], spec["description"], events, spec["submit_at"])


def build(spec: dict) -> Trace:
    if "events" in spec:
        return _recorded(spec)
    t, text = 0.0, ""
    events: list[Event] = []

    def emit(new_text: str) -> None:
        nonlocal text
        text = new_text
        events.append(Event(round(t, 3), text))

    for op in spec["ops"]:
        match op:
            case {"type": str(typed)}:
                step = 1 / op.get("cps", 6)
                for char in typed:
                    t += step
                    emit(text + char)
            case {"paste": str(pasted)}:
                emit(text + pasted)
            case {"paste_code": int(functions)}:
                emit(text + synthetic_code(functions))
            case {"pause": int(seconds) | float(seconds)}:
                t += seconds
            case {"replace": [str(old), str(new)]}:
                if old not in text:
                    raise ValueError(f"replace: {old!r} is not in the input")
                emit(text.replace(old, new, 1))
            case _:
                raise ValueError(f"unknown operation: {op}")
    return Trace(spec["name"], spec["description"], events, round(t, 3))


def load(path: Path) -> Trace:
    return build(json.loads(path.read_text()))
