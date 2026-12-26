import asyncio

from spi.backend import Chunk, Stats

HEAD = "<system>ctx<user>"


class FakeBackend:
    """Records calls; with auto=False each prefill blocks until released."""

    def __init__(self, auto=True, fail=False, ignore_cancel=False):
        self.auto = auto
        self.fail = fail
        self.ignore_cancel = ignore_cancel
        self.gates: list[asyncio.Event] = []
        self.events: list[tuple[str, str]] = []
        self.total = 0

    def names(self, kind):
        return [prompt for name, prompt in self.events if name == kind]

    async def render(self, messages):
        return "".join(f"<{m['role']}>{m['content']}" for m in messages) + "<end>"

    async def prefill(self, prompt):
        gate = asyncio.Event()
        self.gates.append(gate)
        self.events.append(("start", prompt))
        if self.auto:
            gate.set()
        try:
            await gate.wait()
        except asyncio.CancelledError:
            self.events.append(("cancel", prompt))
            if not self.ignore_cancel:
                raise
            await gate.wait()
        if self.fail:
            raise RuntimeError("boom")
        self.events.append(("done", prompt))
        self.total += len(prompt)
        return Stats(processed_tokens=len(prompt))

    async def generate(self, prompt, max_tokens):
        self.events.append(("generate", prompt))
        yield Chunk("o")
        yield Chunk("k", Stats(cached_tokens=1))

    async def processed_total(self):
        return self.total
