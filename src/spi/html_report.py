from __future__ import annotations

from pathlib import Path


def html_report(rows: list[dict], meta: dict, notes: list[str]) -> str:
    raise NotImplementedError


def render_file(results_json: Path, notes_file: Path | None = None) -> Path:
    raise NotImplementedError
