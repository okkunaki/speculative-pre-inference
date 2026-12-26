import json

import httpx
import pytest

from spi.backend import Stats
from spi.llama import LlamaServerBackend

TIMINGS = {"cache_n": 10, "prompt_n": 3, "prompt_ms": 1.5}


def backend(handler):
    return LlamaServerBackend(transport=httpx.MockTransport(handler), slot=2)


def recording(response):
    seen = []

    def handler(request):
        body = json.loads(request.content) if request.content else None
        seen.append((request.url.path, body))
        return response

    return seen, handler


def sse(*events):
    return httpx.Response(200, text="".join(f"data: {json.dumps(e)}\n\n" for e in events))


async def test_a01_render():
    seen, handler = recording(httpx.Response(200, json={"prompt": "<p>"}))
    messages = [{"role": "user", "content": "hi"}]
    assert await backend(handler).render(messages) == "<p>"
    assert seen == [("/apply-template", {"messages": messages})]


async def test_a02_prefill():
    seen, handler = recording(httpx.Response(200, json={"timings": TIMINGS}))
    assert await backend(handler).prefill("abc") == Stats(10, 3, 1.5)
    path, body = seen[0]
    assert path == "/completion"
    assert body == {"prompt": "abc", "n_predict": 0, "cache_prompt": True, "id_slot": 2}


async def test_a03_generate():
    seen, handler = recording(
        sse(
            {"content": "he", "stop": False},
            {"content": "y", "stop": False},
            {"content": "", "stop": True, "timings": TIMINGS},
        )
    )
    chunks = [c async for c in backend(handler).generate("abc", 5)]
    assert [c.text for c in chunks] == ["he", "y", ""]
    assert [c.stats for c in chunks] == [None, None, Stats(10, 3, 1.5)]
    body = seen[0][1]
    assert body["n_predict"] == 5
    assert body["stream"] is True
    assert body["temperature"] == 0
    assert body["cache_prompt"] is True
    assert body["id_slot"] == 2
    assert "seed" in body


async def test_a04_error_in_stream():
    _, handler = recording(sse({"error": {"message": "context too long"}}))
    with pytest.raises(RuntimeError, match="context too long"):
        [c async for c in backend(handler).generate("abc", 5)]


async def test_a05_http_error():
    _, handler = recording(httpx.Response(500, json={}))
    with pytest.raises(httpx.HTTPStatusError):
        await backend(handler).prefill("abc")


async def test_a06_model_name():
    _, handler = recording(httpx.Response(200, json={"data": [{"id": "some-model"}]}))
    assert await backend(handler).model_name() == "some-model"


async def test_a07_processed_total():
    text = "# TYPE llamacpp:prompt_tokens_total counter\nllamacpp:prompt_tokens_total 3328\n"
    seen, handler = recording(httpx.Response(200, text=text))
    assert await backend(handler).processed_total() == 3328
    assert seen == [("/metrics", None)]
