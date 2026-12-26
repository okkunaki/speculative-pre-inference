"""Needs a running server (scripts/serve.sh). Run with: uv run pytest -m integration"""

import asyncio
import time
import uuid

import httpx
import pytest

from spi.llama import LlamaServerBackend
from spi.session import Config, Session

pytestmark = [pytest.mark.integration, pytest.mark.timeout(300)]

URL = "http://127.0.0.1:8089"


def context(functions):
    body = "".join(f"def f_{i}(v):\n    return v * {i}\n\n" for i in range(functions))
    # The nonce comes first so that nothing from earlier tests can be reused.
    return [{"role": "system", "content": f"{uuid.uuid4().hex}\n{body}"}]


@pytest.fixture
async def backend():
    try:
        async with httpx.AsyncClient(timeout=2) as client:
            (await client.get(f"{URL}/health")).raise_for_status()
    except httpx.HTTPError:
        pytest.skip("llama-server is not running")
    backend = LlamaServerBackend(URL)
    yield backend
    await backend.close()


async def answer(session, text):
    chunks = [chunk async for chunk in session.submit(text, max_tokens=24)]
    return "".join(c.text for c in chunks), chunks[-1].stats


async def test_i01_prefill_is_reused(backend):
    history = context(100)
    prompt = await backend.render([*history, {"role": "user", "content": "What is f_7?"}])
    prefilled = await backend.prefill(prompt)
    chunks = [c async for c in backend.generate(prompt, 4)]
    assert chunks[-1].stats.cached_tokens >= prefilled.processed_tokens - 2


async def test_i02_cancel_frees_the_server(backend):
    big = await backend.render(context(500))
    task = asyncio.create_task(backend.prefill(big))
    await asyncio.sleep(2)
    assert not task.done()
    task.cancel()
    start = time.perf_counter()
    await backend.prefill(uuid.uuid4().hex)
    assert time.perf_counter() - start < 5


async def test_i03_same_answer_with_and_without_speculation(backend):
    history = context(100)
    text = "What does f_7 return for v=3? Answer briefly."
    session = Session(backend, history, Config(debounce_s=0.05))
    for end in (10, 25, len(text)):
        session.on_input(text[:end])
        await asyncio.sleep(1.5)
    speculative, stats = await answer(session, text)
    assert stats.cached_tokens > stats.processed_tokens

    # Same prompt evaluated from scratch.
    prompt = await backend.render([*history, {"role": "user", "content": text}])
    body = {"prompt": prompt, "n_predict": 24, "cache_prompt": False, "temperature": 0, "seed": 0}
    async with httpx.AsyncClient(timeout=300) as client:
        cold = (await client.post(f"{URL}/completion", json=body)).json()
    assert speculative == cold["content"]
