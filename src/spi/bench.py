"""Evaluator: replay input traces and compare normal and speculative turns."""

from __future__ import annotations

from dataclasses import dataclass

from .session import Config
from .trace import Trace


@dataclass
class Result:
    trace: str
    context: str
    mode: str
    rep: int
    ttft_ms: float
    e2e_ms: float
    cached_tokens: int
    processed_tokens: int
    total_processed: int
    answer: str
    launched: int = 0
    completed: int = 0
    cancelled: int = 0
    failed: int = 0
    invalidated: int = 0


def percentile(values: list[float], p: float) -> float:
    raise NotImplementedError


async def run_turn(
    backend,
    history,
    trace: Trace,
    *,
    context: str,
    mode: str,
    rep: int = 0,
    config: Config | None = None,
    max_tokens: int = 32,
    time_scale: float = 1.0,
) -> Result:
    raise NotImplementedError


async def run_suite(
    backend,
    traces,
    *,
    contexts,
    reps,
    context_functions,
    config=None,
    max_tokens=32,
    time_scale=1.0,
    on_result=None,
) -> list[Result]:
    raise NotImplementedError


def summarize(results: list[Result]) -> list[dict]:
    raise NotImplementedError


def report(rows: list[dict], meta: dict) -> str:
    raise NotImplementedError
