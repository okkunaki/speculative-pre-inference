"""Startup and investigation time of `claude -p`. Usage: run.py lean:sonnet ..."""

import json
import subprocess
import sys
import time
from pathlib import Path

REPO = str(Path(__file__).resolve().parents[3])
PROMPT = """これは、ユーザーが入力中でまだ送っていない依頼の下書きです。依頼は実行せず、回答も作らないでください。
依頼に答えるときに必要になる情報を読み取り専用で調べて、分かった事実と参照した箇所を 10 行以内で列挙してください。

<draft>
--record で保存する記録に、使ったモデル名も残すようにしたい。
</draft>"""

CONDS = {
    "default": [],
    "lean": ["--strict-mcp-config", "--setting-sources", "project,local"],
    "safe": ["--safe-mode"],
}


def run(cond, model):
    argv = [
        "claude",
        "-p",
        "--model",
        model,
        "--tools",
        "Read,Grep,Glob",
        "--output-format",
        "stream-json",
        "--verbose",
        "--no-session-persistence",
        *CONDS[cond],
    ]
    start = time.monotonic()
    p = subprocess.Popen(
        argv,
        cwd=REPO,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    p.stdin.write(PROMPT)
    p.stdin.close()
    out = {"cond": cond, "model": model, "tool_uses": []}
    for line in p.stdout:
        t = round(time.monotonic() - start, 2)
        try:
            m = json.loads(line)
        except ValueError:
            continue
        kind = m.get("type")
        if kind == "system" and m.get("subtype") == "init":
            out["init_s"] = t
            out["tools"] = m.get("tools")
            out["mcp"] = len(m.get("mcp_servers") or [])
            out["plugins"] = [x.get("name") for x in m.get("plugins") or []]
        if kind == "assistant":
            out.setdefault("first_assistant_s", t)
            for c in m["message"]["content"]:
                if c.get("type") == "tool_use":
                    out.setdefault("first_tool_s", t)
                    out["tool_uses"].append([t, c["name"]])
        if kind == "result":
            out["result_s"] = t
            out["is_error"] = m.get("is_error")
            out["turns"] = m.get("num_turns")
            u = m.get("usage", {})
            out["usage"] = {
                k: u.get(k)
                for k in (
                    "input_tokens",
                    "cache_creation_input_tokens",
                    "cache_read_input_tokens",
                    "output_tokens",
                )
            }
            out["answer"] = m.get("result")
    p.wait()
    out["exit"] = p.returncode
    if p.returncode:
        out["stderr"] = p.stderr.read()[-800:]
    out["tool_uses_n"] = len(out["tool_uses"])
    return out


if __name__ == "__main__":
    for spec in sys.argv[1:]:
        cond, model = spec.split(":")
        print(json.dumps(run(cond, model), ensure_ascii=False), flush=True)
