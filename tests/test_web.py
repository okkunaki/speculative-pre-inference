import time

import pytest
from fakes import FakeBackend
from starlette.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from spi.session import Config
from spi.web import create_app

HEAD = "<system>sys<user>"


def make(backend=None):
    backend = backend or FakeBackend()
    app = create_app(backend, Config(debounce_s=0.02), system_prompt="sys")
    return backend, TestClient(app)


def ask(ws, text):
    ws.send_json({"type": "submit", "text": text})
    tokens = []
    while (message := ws.receive_json())["type"] == "token":
        tokens.append(message["text"])
    return "".join(tokens), message


def test_w01_index():
    _, client = make()
    response = client.get("/")
    assert response.status_code == 200
    assert "<textarea" in response.text


def test_w02_submit_streams_answer():
    _, client = make()
    with client, client.websocket_connect("/ws") as ws:
        answer, done = ask(ws, "hello")
    assert answer == "ok"
    assert done["type"] == "done"
    assert {"ttft_ms", "cached_tokens", "processed_tokens", "metrics"} <= done.keys()


def test_w03_prefills_while_typing():
    backend, client = make()
    with client, client.websocket_connect("/ws") as ws:
        ws.send_json({"type": "input", "text": "one two "})
        time.sleep(0.2)
        assert backend.names("start")[-1] == HEAD + "one two"
        assert backend.names("generate") == []


def test_w04_history_accumulates():
    backend, client = make()
    with client, client.websocket_connect("/ws") as ws:
        ask(ws, "first")
        ask(ws, "second")
    assert backend.names("generate")[-1] == HEAD + "first<assistant>ok<user>second<end>"


def test_w05_speculation_can_be_disabled():
    backend, client = make()
    with client, client.websocket_connect("/ws") as ws:
        ws.send_json({"type": "mode", "speculate": False})
        time.sleep(0.1)
        backend.events.clear()
        ws.send_json({"type": "input", "text": "one two "})
        time.sleep(0.2)
        assert backend.names("start") == []
        assert ask(ws, "one two")[0] == "ok"


def test_w06_backend_failure():
    class Broken(FakeBackend):
        broken = True

        async def generate(self, prompt, max_tokens):
            if self.broken:
                raise RuntimeError("server down")
            async for chunk in super().generate(prompt, max_tokens):
                yield chunk

    backend, client = make(Broken())
    with client, client.websocket_connect("/ws") as ws:
        _, message = ask(ws, "lost")
        assert message["type"] == "error"
        backend.broken = False
        assert ask(ws, "again")[0] == "ok"
    assert "lost" not in backend.names("generate")[-1]


def test_w07_rejects_foreign_origin():
    _, client = make()
    foreign = {"origin": "https://evil.example"}
    with pytest.raises(WebSocketDisconnect), client.websocket_connect("/ws", headers=foreign):
        pass
    with client.websocket_connect("/ws", headers={"origin": "http://127.0.0.1:8765"}):
        pass


@pytest.mark.parametrize("payload", ["not json", '{"type": "nope"}', '{"type": "input"}', "[1]"])
def test_w08_bad_message(payload):
    _, client = make()
    with client, client.websocket_connect("/ws") as ws:
        ws.send_text(payload)
        assert ws.receive_json()["type"] == "error"
        assert ask(ws, "still works")[0] == "ok"
