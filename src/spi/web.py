"""Minimal single-user chat UI to try speculative prefill by hand."""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
from contextlib import aclosing
from dataclasses import asdict, replace
from pathlib import Path
from urllib.parse import urlparse

import uvicorn
from starlette.applications import Starlette
from starlette.responses import FileResponse
from starlette.routing import Route, WebSocketRoute
from starlette.websockets import WebSocket, WebSocketDisconnect

from .backend import Backend, Message, Stats
from .llama import LlamaServerBackend
from .recorder import Recorder
from .session import Config, Session

log = logging.getLogger(__name__)

_INDEX = Path(__file__).parent / "static" / "index.html"
_LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1"}
_MAX_TOKENS = 512
_DEFAULT_PROMPT = "You are a coding assistant."


class _Chat:
    """One connection: a conversation made of one Session per turn."""

    def __init__(
        self,
        socket: WebSocket,
        backend: Backend,
        config: Config,
        system_prompt: str,
        recorder: Recorder | None,
    ):
        self.recorder = recorder
        self.socket = socket
        self.backend = backend
        self.config = config
        self.history: list[Message] = [{"role": "system", "content": system_prompt}]
        self.speculate = True
        self.session: Session
        self.answering: asyncio.Task | None = None
        self.busy = False
        self.typed_while_busy: str | None = None

    async def run(self) -> None:
        await self._new_session()
        try:
            while True:
                await self._handle(await self.socket.receive_text())
        except WebSocketDisconnect:
            pass
        finally:
            if self.answering:
                self.answering.cancel()
                await asyncio.wait([self.answering])
            await self.session.close()

    async def _new_session(self) -> None:
        config = replace(self.config, enabled=self.speculate)
        self.session = Session(self.backend, list(self.history), config)
        await self.session.open()

    async def _handle(self, raw: str) -> None:
        try:
            message = json.loads(raw)
            match message:
                case {"type": "input", "text": str(text)}:
                    self._record("input", text)
                    if self.busy:
                        self.typed_while_busy = text
                    else:
                        self.session.on_input(text)
                case {"type": "submit", "text": str(text)} if not self.busy:
                    self._record("submit", text)
                    self.busy = True
                    self.answering = asyncio.create_task(self._answer(text))
                case {"type": "mode", "speculate": bool(speculate)} if not self.busy:
                    await self.session.close()
                    self.speculate = speculate
                    await self._new_session()
                case {"type": "submit" | "mode"} if self.busy:
                    await self._error("回答の生成中です")
                case _:
                    await self._error("不明なメッセージです")
        except json.JSONDecodeError:
            await self._error("JSON ではありません")

    def _record(self, action: str, text: str) -> None:
        if self.recorder:
            try:
                getattr(self.recorder, action)(text)
            except OSError:
                log.warning("could not record input", exc_info=True)

    async def _answer(self, text: str) -> None:
        session = self.session
        loop = asyncio.get_running_loop()
        submitted = loop.time()
        first = None
        parts: list[str] = []
        stats = Stats()
        try:
            async with aclosing(session.submit(text, _MAX_TOKENS)) as chunks:
                async for chunk in chunks:
                    if chunk.text:
                        first = first or loop.time()
                        parts.append(chunk.text)
                        await self.socket.send_json({"type": "token", "text": chunk.text})
                    stats = chunk.stats or stats
        except Exception as error:
            log.warning("turn failed", exc_info=True)
            await self._next_turn()
            await self._error(str(error))
            return
        self.history += [
            {"role": "user", "content": text},
            {"role": "assistant", "content": "".join(parts)},
        ]
        done = {
            "type": "done",
            "ttft_ms": round(((first or loop.time()) - submitted) * 1000),
            "cached_tokens": stats.cached_tokens,
            "processed_tokens": stats.processed_tokens,
            "metrics": asdict(session.metrics),
        }
        # The next turn must be ready before the client learns that this one ended.
        await self._next_turn()
        await self.socket.send_json(done)

    async def _next_turn(self) -> None:
        await self._new_session()
        if self.typed_while_busy is not None:
            self.session.on_input(self.typed_while_busy)
            self.typed_while_busy = None
        self.busy = False

    async def _error(self, message: str) -> None:
        await self.socket.send_json({"type": "error", "message": message})


def create_app(
    backend: Backend,
    config: Config | None = None,
    system_prompt: str = _DEFAULT_PROMPT,
    record_dir: Path | None = None,
) -> Starlette:
    async def index(_request):
        return FileResponse(_INDEX)

    async def chat(socket: WebSocket) -> None:
        # Browsers always send Origin, so this keeps other sites from driving the model.
        origin = socket.headers.get("origin")
        if origin and urlparse(origin).hostname not in _LOCAL_HOSTS:
            await socket.close(code=1008)
            return
        await socket.accept()
        recorder = Recorder(record_dir) if record_dir else None
        await _Chat(socket, backend, config or Config(), system_prompt, recorder).run()

    return Starlette(routes=[Route("/", index), WebSocketRoute("/ws", chat)])


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:8089", help="llama-server URL")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--context-file", type=Path, help="text added to the system prompt")
    parser.add_argument("--record", type=Path, help="save typed input as traces, e.g. recordings")
    args = parser.parse_args()
    prompt = _DEFAULT_PROMPT
    if args.context_file:
        prompt += "\n\n" + args.context_file.read_text()
    if args.record:
        print(f"typed input is being recorded in {args.record}/")
    app = create_app(LlamaServerBackend(args.url), system_prompt=prompt, record_dir=args.record)
    uvicorn.run(app, host="127.0.0.1", port=args.port)
