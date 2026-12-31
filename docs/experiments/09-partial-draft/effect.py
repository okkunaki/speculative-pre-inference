"""Time of the main run when the investigation saw only part of the request.

Usage: effect.py [reps]. With the default of 6 reps this makes 48 main runs and
24 investigations, and uses quota. Results go to
spi-partial-draft/run-<time>/effect.jsonl under the temporary directory,
not to the repository.
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

REPO = str(Path(__file__).resolve().parents[3])
REPS = int(sys.argv[1]) if len(sys.argv) > 1 else 6
TIMEOUT = 300
# These quote the task and earlier results, so the agents must not find them.
EXCLUDE = [
    "docs/handoff.md",
    "docs/experiments/08-pre-execution-feasibility*",
    "docs/experiments/09-partial-draft*",
]
# The session that starts this script must not set the effort or other settings of the runs.
ENV = {k: v for k, v in os.environ.items() if not k.startswith("CLAUDE")}
ENV["CLAUDE_CODE_PLUGIN_DIRS"] = ""
TASKS = {
    "explain": "--record で保存する記録に、使ったモデル名も残すようにしたい。変更方針を説明して。ファイルは変更しないで。",
    "edit": "--record で保存する記録に、使ったモデル名も残すようにして。テストと文書は変えない。テストの実行とコミットは不要。",
}
# Both tasks start with these, so one investigation per rep serves both.
PARTIAL = {
    "late": "--record で保存する記録に、使ったモデル名も",
    "early": "--record で保存する記録に、",
}
CONDS = ["none", "full", *PARTIAL]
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

WORK = os.path.realpath(tempfile.mkdtemp(prefix="spi-effect-"))
COPY = os.path.join(WORK, "copy")
PRISTINE = os.path.join(WORK, "pristine")
ORIG = os.path.join(WORK, "orig.tar")


def extract(to):
    shutil.rmtree(to, ignore_errors=True)
    os.makedirs(to)
    subprocess.run(["tar", "-xf", ORIG, "-C", to], check=True)


def inside(path):
    full = os.path.realpath(os.path.join(COPY, path))
    return full == COPY or full.startswith(COPY + os.sep)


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
        env=ENV,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
    )
    timer = threading.Timer(TIMEOUT, p.kill)
    timer.start()
    p.stdin.write(prompt)
    p.stdin.close()
    out = {
        "tools": [],
        "files": [],
        "outside": [],
        "answer": "",
        "model": None,
        "seconds": None,
        "turns": None,
        "cost_usd": None,
        "output_tokens": None,
        "error": True,
    }
    for line in p.stdout:
        try:
            m = json.loads(line)
        except ValueError:
            continue
        if m.get("type") == "system" and m.get("subtype") == "init":
            out["model"] = m.get("model")
        if m.get("type") == "assistant":
            for c in m["message"]["content"]:
                if c.get("type") != "tool_use":
                    continue
                out["tools"].append(c["name"])
                path = c["input"].get("file_path") or c["input"].get("path")
                if not path:
                    continue
                if not inside(path):
                    out["outside"].append(path)
                elif c["name"] == "Read" and path not in out["files"]:
                    out["files"].append(path)
        if m.get("type") == "result":
            out.update(
                seconds=round(time.monotonic() - start, 1),
                turns=m.get("num_turns"),
                cost_usd=m.get("total_cost_usd"),
                answer=m.get("result") or "",
                error=m.get("is_error"),
                output_tokens=m.get("usage", {}).get("output_tokens"),
            )
    p.wait()
    timer.cancel()
    return out


def command(argv):
    env = {**ENV, "PYTHONPATH": os.path.join(COPY, "src"), "PYTHONDONTWRITEBYTECODE": "1"}
    try:
        r = subprocess.run(
            argv, cwd=COPY, env=env, capture_output=True, text=True, timeout=TIMEOUT, check=False
        )
    except subprocess.TimeoutExpired:
        return {"ok": False, "tail": "timeout"}
    return {"ok": r.returncode == 0, "tail": (r.stdout + r.stderr)[-1500:]}


def checks():
    ruff = os.path.join(REPO, ".venv/bin/ruff")
    python = os.path.join(REPO, ".venv/bin/python")
    return {
        "pytest": command([python, "-m", "pytest", "-q", "-p", "no:cacheprovider"]),
        "ruff": command([ruff, "check", "--no-cache", "."]),
        "format": command([ruff, "format", "--check", "--no-cache", "."]),
    }


def diff():
    return subprocess.run(
        ["diff", "-ruN", "-x", "__pycache__", "../pristine", "."],
        cwd=COPY,
        capture_output=True,
        text=True,
        check=False,
    ).stdout


def main():
    assert all(t.startswith(d) for t in TASKS.values() for d in PARTIAL.values())
    stamp = time.strftime("%Y%m%d-%H%M%S")
    results = os.path.join(tempfile.gettempdir(), "spi-partial-draft", f"run-{stamp}")
    os.makedirs(results)
    out = os.path.join(results, "effect.jsonl")
    print(f"results: {out}", flush=True)

    excluded = [f":(exclude){p}" for p in EXCLUDE]
    subprocess.run(
        ["git", "-C", REPO, "archive", "-o", ORIG, "HEAD", "--", ".", *excluded], check=True
    )
    extract(PRISTINE)
    extract(COPY)
    imported = command(
        [os.path.join(REPO, ".venv/bin/python"), "-c", "import spi;print(spi.__file__)"]
    )
    if not imported["tail"].startswith(COPY):
        sys.exit(f"the checks would not test the copy: {imported['tail']}")
    broken = {name: r["tail"] for name, r in checks().items() if not r["ok"]}
    if broken:
        sys.exit(f"the checks fail before any change: {broken}")

    def save(row):
        with open(out, "a") as f:
            f.write(json.dumps(row, ensure_ascii=False).replace(WORK, "<work>") + "\n")

    def look(rep, task, cond, draft):
        extract(COPY)
        looked = claude(LOOK.format(draft), "Read,Grep,Glob", "default")
        save({"kind": "look", "rep": rep, "task": task, "cond": cond, **looked})
        if looked["error"] or not looked["answer"]:
            sys.exit(f"investigation failed: rep={rep} task={task} cond={cond}")
        return looked

    for rep in range(REPS):
        partial = {cond: look(rep, "shared", cond, draft) for cond, draft in PARTIAL.items()}
        for task, prompt in TASKS.items():
            looks = {"full": look(rep, task, "full", prompt), **partial}
            texts = {"none": prompt}
            texts.update({c: prompt + NOTE.format(x["answer"]) for c, x in looks.items()})
            shift = rep % len(CONDS)
            for cond in CONDS[shift:] + CONDS[:shift]:
                text = texts[cond]
                extract(COPY)
                tools = "Read,Grep,Glob" if task == "explain" else "Read,Grep,Glob,Edit,Write"
                r = claude(text, tools, "default" if task == "explain" else "acceptEdits")
                changes = diff()
                row = {
                    "kind": "main",
                    "rep": rep,
                    "task": task,
                    "cond": cond,
                    **r,
                    "chars": len(text),
                    "changed_files": changes.count("\n+++ "),
                    "diff": changes,
                    "checks": checks() if task == "edit" else None,
                }
                save(row)
                brief = {
                    k: row[k]
                    for k in ("rep", "task", "cond", "seconds", "turns", "changed_files", "error")
                }
                brief["checks"] = row["checks"] and all(c["ok"] for c in row["checks"].values())
                brief["look_s"] = cond != "none" and looks[cond]["seconds"]
                print(json.dumps(brief), flush=True)
                if r["error"]:
                    sys.exit(f"main run failed: rep={rep} task={task} cond={cond}")
    shutil.rmtree(WORK, ignore_errors=True)
    print("done", flush=True)


main()
