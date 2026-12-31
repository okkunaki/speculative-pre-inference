"""Judge the result of effect.py. Usage: analyze.py effect.jsonl"""

import json
import sys
from pathlib import Path
from statistics import median, quantiles

MIN_REDUCTION = 0.2
MIN_FASTER = 5
MAX_LOOK_S = 15

rows = [json.loads(line) for line in Path(sys.argv[1]).read_text().splitlines()]
looks = [r for r in rows if r["kind"] == "look"]
mains = [r for r in rows if r["kind"] == "main"]

for task in ("explain", "edit"):
    by_cond = {
        cond: {r["rep"]: r for r in mains if r["task"] == task and r["cond"] == cond}
        for cond in ("none", "answer", "answer+files")
    }
    base = [r["seconds"] for r in by_cond["none"].values()]
    q1, _, q3 = quantiles(base, n=4, method="inclusive")
    print(f"\n## {task}")
    for cond, runs in by_cond.items():
        seconds = [runs[i]["seconds"] for i in sorted(runs)]
        line = f"{cond:13} median {median(seconds):5.1f}  {seconds}"
        line += f"  tools {median(len(r['tools']) for r in runs.values())}"
        line += f"  reads {median(r['tools'].count('Read') for r in runs.values())}"
        if task == "edit":
            passed = sum(
                r["checks"]["pytest"]["ok"] and r["checks"]["ruff"]["ok"] for r in runs.values()
            )
            formatted = sum(r["checks"]["format"]["ok"] for r in runs.values())
            line += f"  checks {passed}/{len(runs)}  format {formatted}/{len(runs)}"
            line += f"  files {[runs[i]['changed_files'] for i in sorted(runs)]}"
        print(line)
        if cond == "none":
            continue
        gap = median(base) - median(seconds)
        reduction = gap / median(base)
        faster = sum(runs[i]["seconds"] < by_cond["none"][i]["seconds"] for i in runs)
        print(
            f"{'':13} reduction {reduction:.0%} (>= {MIN_REDUCTION:.0%}: {reduction >= MIN_REDUCTION})"
            f", faster {faster}/{len(runs)} (>= {MIN_FASTER}: {faster >= MIN_FASTER})"
            f", gap {gap:.1f} vs IQR {q3 - q1:.1f} ({gap > q3 - q1})"
        )

look_s = [r["seconds"] for r in looks]
print(
    f"\ninvestigation median {median(look_s):.1f}s (<= {MAX_LOOK_S}: {median(look_s) <= MAX_LOOK_S})"
    f"  {look_s}"
)
print(f"total cost ${sum(r['cost_usd'] or 0 for r in rows):.2f}")
print(f"models {sorted({r['model'] for r in rows if r['model']})}")
print(f"paths outside the copy {[p for r in rows for p in r['outside']]}")
