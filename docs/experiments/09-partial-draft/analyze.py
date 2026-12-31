"""Judge the result of effect.py. Usage: analyze.py effect.jsonl

Quality of the explanations is judged by reading them, not here.
"""

import json
import re
import sys
from pathlib import Path
from statistics import median, quantiles

MIN_REDUCTION = 0.2
MIN_SHARE_OF_FULL = 0.5
MIN_FASTER = 5
MAX_LOOK_S = 15
CONDS = ("none", "full", "late", "early")

rows = [json.loads(line) for line in Path(sys.argv[1]).read_text().splitlines()]
looks = [r for r in rows if r["kind"] == "look"]
mains = [r for r in rows if r["kind"] == "main"]

for task in ("explain", "edit"):
    by_cond = {
        cond: {r["rep"]: r for r in mains if r["task"] == task and r["cond"] == cond}
        for cond in CONDS
    }
    base = [r["seconds"] for r in by_cond["none"].values()]
    q1, _, q3 = quantiles(base, n=4, method="inclusive")
    full_reduction = None
    print(f"\n## {task}")
    for cond, runs in by_cond.items():
        seconds = [runs[i]["seconds"] for i in sorted(runs)]
        line = f"{cond:6} median {median(seconds):5.1f}  {seconds}"
        line += f"  tools {median(len(r['tools']) for r in runs.values())}"
        line += f"  reads {median(r['tools'].count('Read') for r in runs.values())}"
        if task == "edit":
            passed = sum(
                r["checks"]["pytest"]["ok"] and r["checks"]["ruff"]["ok"] for r in runs.values()
            )
            formatted = sum(r["checks"]["format"]["ok"] for r in runs.values())
            touched = sum(
                bool(re.search(r"^\+\+\+ \./(tests|docs)/", r["diff"], re.MULTILINE))
                for r in runs.values()
            )
            line += f"  checks {passed}/{len(runs)}  format {formatted}/{len(runs)}"
            line += f"  tests or docs changed {touched}/{len(runs)}"
        print(line)
        if cond == "none":
            continue
        gap = median(base) - median(seconds)
        reduction = gap / median(base)
        faster = sum(runs[i]["seconds"] < by_cond["none"][i]["seconds"] for i in runs)
        line = f"{'':6} reduction {reduction:.0%}, faster {faster}/{len(runs)}"
        line += f", gap {gap:.1f} vs IQR {q3 - q1:.1f}"
        if cond == "full":
            full_reduction = reduction
            ok = reduction >= MIN_REDUCTION and faster >= MIN_FASTER and gap > q3 - q1
        else:
            share = reduction / full_reduction if full_reduction > 0 else 0
            line += f", share of full {share:.0%}"
            ok = share >= MIN_SHARE_OF_FULL and faster >= MIN_FASTER
        print(f"{line}  -> speed {'pass' if ok else 'fail'}")

print()
for cond in CONDS[1:]:
    seconds = [r["seconds"] for r in looks if r["cond"] == cond]
    print(
        f"investigation {cond:5} median {median(seconds):.1f}s"
        f" (<= {MAX_LOOK_S}: {median(seconds) <= MAX_LOOK_S})  {seconds}"
    )
print(f"total cost ${sum(r['cost_usd'] or 0 for r in rows):.2f}")
print(f"models {sorted({r['model'] for r in rows if r['model']})}")
print(f"paths outside the copy {[p for r in rows for p in r['outside']]}")
