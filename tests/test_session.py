import asyncio

import pytest
from fakes import HEAD, FakeBackend

from spi.backend import Chunk
from spi.session import Config, Session

HISTORY = [{"role": "system", "content": "ctx"}]
DEBOUNCE = 0.03
SETTLE = 0.1


def make(backend=None, **config):
    backend = backend or FakeBackend()
    config = Config(**{"debounce_s": DEBOUNCE, "growth_chars": 1000, **config})
    return backend, Session(backend, HISTORY, config)


async def settle():
    await asyncio.sleep(SETTLE)


async def collect(session, text):
    return [chunk.text async for chunk in session.submit(text)]


async def test_s01_on_input_does_not_block_or_start_early():
    backend, session = make(debounce_s=10)
    session.on_input("hello there ")
    await asyncio.sleep(0.02)
    assert backend.events == []
    await session.close()


async def test_s02_prefills_head_and_stable_prefix():
    backend, session = make()
    session.on_input("explain the funct")
    await settle()
    assert backend.names("start") == [HEAD + "explain the"]


async def test_s03_debounces_rapid_typing():
    backend, session = make()
    for text in ["one ", "one two ", "one two three "]:
        session.on_input(text)
        await asyncio.sleep(0.005)
    await settle()
    assert backend.names("start") == [HEAD + "one two three"]


async def test_s04_large_paste_starts_immediately():
    backend, session = make(debounce_s=10, growth_chars=20)
    session.on_input("x " * 30)
    await asyncio.sleep(0.02)
    assert len(backend.names("start")) == 1
    await session.close()


async def test_s05_extension_waits_for_inflight():
    backend, session = make(FakeBackend(auto=False))
    session.on_input("one ")
    await settle()
    session.on_input("one two ")
    await settle()
    assert backend.names("start") == [HEAD + "one"]
    assert backend.names("cancel") == []
    backend.gates[0].set()
    await settle()
    assert backend.names("start") == [HEAD + "one", HEAD + "one two"]
    await session.close()


async def test_s06_divergent_edit_cancels_inflight():
    backend, session = make(FakeBackend(auto=False))
    session.on_input("one two ")
    await settle()
    session.on_input("uno two ")
    await settle()
    assert backend.names("cancel") == [HEAD + "one two"]
    assert backend.names("start")[-1] == HEAD + "uno two"
    assert session.metrics.cancelled == 1
    await session.close()


async def test_s07_submit_waits_for_useful_inflight():
    backend, session = make(FakeBackend(auto=False))
    session.on_input("one two ")
    await settle()
    answer = asyncio.create_task(collect(session, "one two three"))
    await settle()
    assert backend.names("generate") == []
    backend.gates[0].set()
    assert await answer == ["o", "k"]
    assert [name for name, _ in backend.events] == ["start", "done", "generate"]


async def test_s08_submit_cancels_divergent_inflight():
    backend, session = make(FakeBackend(auto=False))
    session.on_input("one two ")
    await settle()
    await asyncio.wait_for(collect(session, "something else"), 1)
    assert [name for name, _ in backend.events] == ["start", "cancel", "generate"]


async def test_s09_generates_from_rendered_final_input():
    backend, session = make()
    session.on_input("one two ")
    await settle()
    assert await collect(session, "one two three") == ["o", "k"]
    assert backend.names("generate") == [HEAD + "one two three<end>"]


async def test_s10_never_generates_before_submit():
    backend, session = make()
    await session.open()
    session.on_input("delete all files ")
    await settle()
    assert backend.names("generate") == []
    await session.close()


async def test_s11_prefill_failure_falls_back():
    _, session = make(FakeBackend(fail=True))
    session.on_input("one two ")
    await settle()
    assert await collect(session, "one two three") == ["o", "k"]
    assert session.metrics.failed == 1
    assert session.metrics.completed == 0


async def test_s12_budget_stops_speculation():
    backend, session = make(max_speculative_tokens=1)
    session.on_input("one ")
    await settle()
    session.on_input("one two ")
    await settle()
    assert len(backend.names("start")) == 1
    assert await collect(session, "one two") == ["o", "k"]


async def test_s13_disabled():
    backend, session = make(enabled=False)
    await session.open()
    session.on_input("one two ")
    await settle()
    await collect(session, "one two")
    assert [name for name, _ in backend.events] == ["generate"]


async def test_s14_open_warms_context():
    backend, session = make()
    await session.open()
    await settle()
    assert backend.names("start") == [HEAD]
    await session.close()


async def test_s15_single_use():
    _, session = make()
    await collect(session, "one")
    with pytest.raises(RuntimeError):
        session.on_input("two")
    with pytest.raises(RuntimeError):
        await collect(session, "two")


async def test_s16_close_stops_everything():
    backend, session = make(FakeBackend(auto=False))
    session.on_input("one ")
    await settle()
    session.on_input("one two ")
    await session.close()
    await settle()
    assert backend.names("cancel") == [HEAD + "one"]
    assert len(backend.names("start")) == 1


async def test_s17_counts_invalidated():
    _, session = make()
    for text in ["alpha ", "beta ", "beta gamma "]:
        session.on_input(text)
        await settle()
    await collect(session, "beta gamma delta")
    assert session.metrics.launched == 3
    assert session.metrics.invalidated == 1


async def test_s18_late_completion_of_stale_prefill():
    backend, session = make(FakeBackend(auto=False, ignore_cancel=True))
    session.on_input("one ")
    await settle()
    session.on_input("two ")
    await settle()
    backend.gates[0].set()
    await settle()
    session.on_input("two three ")
    await settle()
    # "two" is still running, so its extension must not start yet.
    assert backend.names("start") == [HEAD + "one", HEAD + "two"]
    backend.gates[1].set()
    await settle()
    assert backend.names("start")[-1] == HEAD + "two three"
    backend.gates[2].set()  # this backend ignores cancellation, so release it before closing
    await session.close()


async def test_s19_submit_before_debounce():
    backend, session = make()
    session.on_input("one two ")
    await collect(session, "one two")
    await settle()
    assert [name for name, _ in backend.events] == ["generate"]


async def test_s20_template_without_sentinel():
    class Lossy(FakeBackend):
        async def render(self, messages):
            return "<whole prompt>"

    backend, session = make(Lossy())
    session.on_input("one two ")
    await settle()
    assert backend.names("start") == []
    assert session.metrics.failed == 1
    assert await collect(session, "one two") == ["o", "k"]


async def test_s21_closing_the_answer_stops_generation():
    class Endless(FakeBackend):
        stopped = False

        async def generate(self, prompt, max_tokens):
            try:
                while True:
                    yield Chunk("x")
            finally:
                self.stopped = True

    backend, session = make(Endless())
    stream = session.submit("go")
    assert (await anext(stream)).text == "x"
    await stream.aclose()
    assert backend.stopped
