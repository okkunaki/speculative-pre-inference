"""Time of the main run with and without the investigation attached.

18 main runs and 6 investigations; uses quota. Results go to
spi-pre-execution/effect.jsonl under the temporary directory, not to the repository.
"""

import json
import os
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

HERE = os.path.join(tempfile.gettempdir(), "spi-pre-execution")
REPO = str(Path(__file__).resolve().parents[3])
COPY = os.path.join(HERE, "copy")
ORIG = os.path.join(HERE, "orig.tar")
TASKS = {
    "explain": "--record で保存する記録に、使ったモデル名も残すようにしたい。変更方針を説明して。ファイルは変更しないで。",
    "edit": "--record で保存する記録に、使ったモデル名も残すようにして。テストの実行とコミットは不要。",
}
LOOK = """これは、ユーザーが入力中でまだ送っていない依頼の下書きです。依頼は実行せず、回答も作らないでください。
依頼に答えるときに必要になる情報を読み取り専用で調べて、分かった事実と参照した箇所を 10 行以内で列挙してください。

<draft>
{}
</draft>"""
NOTE = """

<pre_investigation>
送信前に読み取り専用で調べた結果です。確認済みの事実として使い、同じ調査は繰り返さないでください。
{}
</pre_investigation>"""


def fresh():
    shutil.rmtree(COPY, ignore_errors=True)
    os.makedirs(COPY)
    subprocess.run(["tar", "-xf", ORIG, "-C", COPY], check=True)


def claude(prompt, tools, mode):
    argv = [
        "claude",
        "-p",
        "--model",
        "sonnet",
        "--tools",
        tools,
        "--strict-mcp-config",
        "--setting-sources",
        "project,local",
        "--no-session-persistence",
        "--permission-mode",
        mode,
        "--output-format",
        "stream-json",
        "--verbose",
    ]
    start = time.monotonic()
    p = subprocess.Popen(
        argv,
        cwd=COPY,
        env={**os.environ, "CLAUDE_CODE_PLUGIN_DIRS": ""},
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
    )
    p.stdin.write(prompt)
    p.stdin.close()
    out = {"tools": [], "files": [], "answer": "", "turns": None, "error": True}
    for line in p.stdout:
        m = json.loads(line)
        if m.get("type") == "assistant":
            for c in m["message"]["content"]:
                if c.get("type") == "tool_use":
                    out["tools"].append(c["name"])
                    path = c["input"].get("file_path")
                    if c["name"] == "Read" and path and path not in out["files"]:
                        out["files"].append(path)
        if m.get("type") == "result":
            out.update(
                seconds=round(time.monotonic() - start, 1),
                turns=m.get("num_turns"),
                answer=m.get("result") or "",
                error=m.get("is_error"),
                output_tokens=m.get("usage", {}).get("output_tokens"),
            )
    p.wait()
    return out


def contents(paths):
    parts = []
    for path in paths:
        if os.path.isfile(path):
            parts.append(f'<file path="{path}">\n{Path(path).read_text()}\n</file>')
    return "\n".join(parts)


os.makedirs(HERE, exist_ok=True)
subprocess.run(["git", "-C", REPO, "archive", "-o", ORIG, "HEAD"], check=True)
rows = []
for rep in range(3):
    for task, prompt in TASKS.items():
        fresh()
        looked = claude(LOOK.format(prompt), "Read,Grep,Glob", "default")
        summary = looked["answer"]
        full = summary + "\n\n調査で読んだファイルの中身:\n" + contents(looked["files"])
        conds = [
            ("none", prompt),
            ("summary", prompt + NOTE.format(summary)),
            ("files", prompt + NOTE.format(full)),
        ]
        conds = conds[rep:] + conds[:rep]
        for cond, text in conds:
            fresh()
            tools = "Read,Grep,Glob" if task == "explain" else "Read,Grep,Glob,Edit,Write"
            r = claude(text, tools, "default" if task == "explain" else "acceptEdits")
            changed = subprocess.run(
                "mkdir -p ../o && tar -xf ../orig.tar -C ../o && diff -rq ../o . | wc -l; rm -r ../o",
                shell=True,
                check=False,
                cwd=COPY,
                capture_output=True,
                text=True,
            ).stdout.strip()
            row = {
                "rep": rep,
                "task": task,
                "cond": cond,
                "seconds": r.get("seconds"),
                "turns": r["turns"],
                "tools": len(r["tools"]),
                "reads": r["tools"].count("Read"),
                "out": r.get("output_tokens"),
                "changed_files": int(changed or 0),
                "error": r["error"],
                "chars": len(text),
                "look_s": looked.get("seconds"),
            }
            rows.append(row)
            print(json.dumps(row), flush=True)
            with open(os.path.join(HERE, "effect.jsonl"), "a") as f:
                f.write(
                    json.dumps(
                        {**row, "answer": r["answer"], "summary": summary}, ensure_ascii=False
                    )
                    + "\n"
                )
