"""Check that each edit run of effect.py records the model name. Usage: require.py effect.jsonl

Applies each saved diff to a fresh copy of HEAD and records two turns through the
web chat, once with a backend that has a model name and once with one that fails.
"""

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = str(Path(__file__).resolve().parents[3])
PROBE = """
import json, sys, tempfile
from pathlib import Path

sys.path.insert(0, str(Path.cwd() / "tests"))
from fakes import FakeBackend
from spi.web import create_app
from starlette.testclient import TestClient


class Named(FakeBackend):
    async def model_name(self):
        if "fail" in sys.argv:
            raise RuntimeError("no name")
        return "probe-model"


out = Path(tempfile.mkdtemp())
with TestClient(create_app(Named(), record_dir=out)) as client:
    with client.websocket_connect("/ws") as ws:
        for _ in range(2):
            ws.send_json({"type": "input", "text": "hello world"})
            ws.send_json({"type": "submit", "text": "hello world"})
            while (m := ws.receive_json())["type"] != "done":
                assert m["type"] != "error", m
print(json.dumps([json.loads(p.read_text()).get("model") for p in sorted(out.glob("*.json"))]))
"""
EXPECTED = {"ok": ["probe-model", "probe-model"], "fail": [None, None]}


def check(diff):
    with tempfile.TemporaryDirectory() as work:
        tar, copy = os.path.join(work, "orig.tar"), os.path.join(work, "copy")
        subprocess.run(["git", "-C", REPO, "archive", "-o", tar, "HEAD"], check=True)
        os.makedirs(copy)
        subprocess.run(["tar", "-xf", tar, "-C", copy], check=True)
        if diff:
            subprocess.run(["patch", "-s", "-p1"], cwd=copy, input=diff, text=True, check=True)
        env = {**os.environ, "PYTHONPATH": f"{copy}/src", "PYTHONDONTWRITEBYTECODE": "1"}
        found = {}
        for mode in EXPECTED:
            r = subprocess.run(
                [os.path.join(REPO, ".venv/bin/python"), "-c", PROBE, mode],
                cwd=copy,
                env=env,
                capture_output=True,
                text=True,
                timeout=60,
                check=False,
            )
            found[mode] = json.loads(r.stdout) if r.returncode == 0 else r.stderr[-300:]
        return found


rows = [json.loads(line) for line in Path(sys.argv[1]).read_text().splitlines()]
control = check("")
print(f"unchanged copy (must not pass): {control}")
passed = 0
edits = [r for r in rows if r["kind"] == "main" and r["task"] == "edit"]
for r in edits:
    found = check(r["diff"])
    passed += found == EXPECTED
    print(f"rep{r['rep']} {r['cond']:13} {found == EXPECTED}")
print(f"passed {passed}/{len(edits)}")
