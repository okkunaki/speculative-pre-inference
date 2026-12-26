"""Minimal single-user chat UI to try speculative prefill by hand."""

from __future__ import annotations

from starlette.applications import Starlette

from .backend import Backend
from .session import Config


def create_app(
    backend: Backend,
    config: Config | None = None,
    system_prompt: str = "You are a coding assistant.",
) -> Starlette:
    return Starlette()


def main() -> None:
    raise NotImplementedError
