"""Like 08's require.py, but starts the app through spi.web.main(). Usage: require_main.py effect.jsonl

require.py calls create_app itself, so it misses an implementation that hands the
model name to create_app from main(). Added after the results were seen.
"""

import json
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parents[1] / "08-pre-execution-feasibility" / "require.py"
START = "with TestClient(create_app(Named(), record_dir=out)) as client:"
THROUGH_MAIN = """import contextlib, io
import uvicorn
from spi import web

apps = []
Named.mode = sys.argv[1:]
web.LlamaServerBackend = lambda *args, **kwargs: Named()
uvicorn.run = lambda app, **kwargs: apps.append(app)
sys.argv = ["spi-web", "--record", str(out)]
with contextlib.redirect_stdout(io.StringIO()):
    web.main()
with TestClient(apps[0]) as client:"""


def main():
    ns = {"__file__": str(BASE)}
    exec(BASE.read_text().split("rows = [json.loads")[0], ns)  # noqa: S102
    probe = ns["PROBE"]
    assert START in probe and 'if "fail" in sys.argv:' in probe
    probe = probe.replace(START, THROUGH_MAIN).replace('"fail" in sys.argv', '"fail" in self.mode')
    ns["PROBE"] = probe

    rows = [json.loads(line) for line in Path(sys.argv[1]).read_text().splitlines()]
    print(f"unchanged copy (must not pass): {ns['check']('')}")
    edits = [r for r in rows if r["kind"] == "main" and r["task"] == "edit"]
    passed = 0
    for r in edits:
        found = ns["check"](r["diff"])
        passed += found == ns["EXPECTED"]
        print(f"rep{r['rep']} {r['cond']:6} {found == ns['EXPECTED']}")
    print(f"passed {passed}/{len(edits)}")


main()
