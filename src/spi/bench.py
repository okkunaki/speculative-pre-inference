"""Evaluator: replay input traces and compare normal and speculative turns."""

from __future__ import annotations

import argparse
import asyncio
import json
import uuid
from collections.abc import Callable
from dataclasses import asdict, dataclass, replace
from datetime import datetime
from pathlib import Path
from statistics import median

from .backend import Stats
from .llama import LlamaServerBackend
from .session import Config, Session
from .trace import Trace, load, synthetic_code

MODES = ("baseline", "speculative")
REUSE_THRESHOLD = 16


@dataclass
class Result:
    trace: str
    context: str
    mode: str
    rep: int
    ttft_ms: float
    e2e_ms: float
    cached_tokens: int
    processed_tokens: int
    total_processed: int
    answer: str
    launched: int = 0
    completed: int = 0
    cancelled: int = 0
    failed: int = 0
    invalidated: int = 0


def percentile(values: list[float], p: float) -> float:
    ordered = sorted(values)
    position = (len(ordered) - 1) * p / 100
    low = int(position)
    high = min(low + 1, len(ordered) - 1)
    return ordered[low] + (ordered[high] - ordered[low]) * (position - low)


async def run_turn(
    backend,
    history,
    trace: Trace,
    *,
    context: str,
    mode: str,
    rep: int = 0,
    config: Config | None = None,
    max_tokens: int = 32,
    time_scale: float = 1.0,
) -> Result:
    # An unrelated prompt evicts whatever the previous run left in the slot.
    await backend.prefill(f"reset {uuid.uuid4().hex}")
    session = Session(backend, history, replace(config or Config(), enabled=mode == "speculative"))
    if context == "warm":
        await backend.prefill(await session.render_head())
    before = await backend.processed_total()

    loop = asyncio.get_running_loop()
    start = loop.time()

    async def sleep_until(t: float) -> None:
        await asyncio.sleep(max(0.0, start + t * time_scale - loop.time()))

    try:
        await session.open()
        for event in trace.events:
            await sleep_until(event.t)
            session.on_input(event.text)
        await sleep_until(trace.submit_at)

        submitted = loop.time()
        first = None
        parts: list[str] = []
        stats = Stats()
        async for chunk in session.submit(trace.final_text, max_tokens):
            if first is None and (chunk.text or chunk.stats):
                first = loop.time()
            parts.append(chunk.text)
            stats = chunk.stats or stats
        finished = loop.time()
    finally:
        await session.close()

    metrics = session.metrics
    return Result(
        trace=trace.name,
        context=context,
        mode=mode,
        rep=rep,
        ttft_ms=((first or finished) - submitted) * 1000,
        e2e_ms=(finished - submitted) * 1000,
        cached_tokens=stats.cached_tokens,
        processed_tokens=stats.processed_tokens,
        total_processed=await backend.processed_total() - before,
        answer="".join(parts),
        launched=metrics.launched,
        completed=metrics.completed,
        cancelled=metrics.cancelled,
        failed=metrics.failed,
        invalidated=metrics.invalidated,
    )


async def run_suite(
    backend,
    traces: list[Trace],
    *,
    contexts: list[str],
    reps: int,
    context_functions: int,
    config: Config | None = None,
    max_tokens: int = 32,
    time_scale: float = 1.0,
    on_result: Callable[[Result], None] | None = None,
) -> list[Result]:
    results = []
    for rep in range(reps):
        # Alternate the order so that drift (e.g. thermal) does not favor one mode.
        modes = MODES if rep % 2 == 0 else MODES[::-1]
        for context in contexts:
            for trace in traces:
                # The nonce comes first so nothing is reused from other pairs.
                system = (
                    f"{uuid.uuid4().hex}\nYou are a coding assistant. Project source:\n\n"
                    + synthetic_code(context_functions)
                )
                history = [{"role": "system", "content": system}]
                for mode in modes:
                    result = await run_turn(
                        backend,
                        history,
                        trace,
                        context=context,
                        mode=mode,
                        rep=rep,
                        config=config,
                        max_tokens=max_tokens,
                        time_scale=time_scale,
                    )
                    results.append(result)
                    if on_result:
                        on_result(result)
    return results


def summarize(results: list[Result]) -> list[dict]:
    groups: dict[tuple[str, str], dict[str, dict[int, Result]]] = {}
    for result in results:
        group = groups.setdefault((result.context, result.trace), {mode: {} for mode in MODES})
        group[result.mode][result.rep] = result

    rows = []
    for (context, trace), group in groups.items():
        base, spec = group["baseline"], group["speculative"]
        reps = sorted(base.keys() & spec.keys())
        row = {"context": context, "trace": trace, "reps": len(reps)}
        for mode, runs in group.items():
            row[f"{mode}_ttft_p50"] = percentile([runs[r].ttft_ms for r in reps], 50)
            row[f"{mode}_ttft_p95"] = percentile([runs[r].ttft_ms for r in reps], 95)
            row[f"{mode}_e2e_p50"] = percentile([runs[r].e2e_ms for r in reps], 50)
        saved = [base[r].processed_tokens - spec[r].processed_tokens for r in reps]
        row["reuse_rate"] = sum(s >= REUSE_THRESHOLD for s in saved) / len(reps)
        row["extra_tokens"] = median(spec[r].total_processed for r in reps) - median(
            base[r].total_processed for r in reps
        )
        launched = sum(spec[r].launched for r in reps)
        invalidated = sum(spec[r].invalidated for r in reps)
        row["invalidation_rate"] = invalidated / launched if launched else 0.0
        row["answer_match_rate"] = sum(spec[r].answer == base[r].answer for r in reps) / len(reps)
        rows.append(row)
    return rows


def report(rows: list[dict], meta: dict) -> str:
    lines = ["# ベンチマーク結果", "", "## 測定条件", ""]
    lines += [f"- {key}: {value}" for key, value in meta.items()]
    lines += [
        "",
        "## 結果",
        "",
        (
            "TTFT と E2E はミリ秒。「通常 → 先行」の順。指標の定義は"
            "[設計 04](../docs/design/04-evaluator.md)。"
        ),
        "",
        (
            "| 履歴 | トレース | TTFT p50 | TTFT p95 | E2E p50 | 再利用成功率 "
            "| 追加トークン | 無効化率 | 回答一致率 |"
        ),
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for row in rows:
        pairs = [
            f"{row[f'baseline_{key}']:.0f} → {row[f'speculative_{key}']:.0f}"
            for key in ("ttft_p50", "ttft_p95", "e2e_p50")
        ]
        cells = [
            row["context"],
            row["trace"],
            *pairs,
            f"{row['reuse_rate']:.0%}",
            f"{row['extra_tokens']:+.0f}",
            f"{row['invalidation_rate']:.0%}",
            f"{row['answer_match_rate']:.0%}",
        ]
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines) + "\n"


async def _run(args: argparse.Namespace) -> None:
    traces = [load(path) for path in sorted(args.traces.glob("*.json"))]
    traces = [t for t in traces if not args.only or t.name in args.only]
    backend = LlamaServerBackend(args.url)
    config = Config()
    args.out.mkdir(parents=True, exist_ok=True)

    def progress(r: Result) -> None:
        print(f"{r.rep} {r.context:4} {r.trace:18} {r.mode:11} ttft={r.ttft_ms:7.0f}ms", flush=True)

    try:
        meta = {
            "実施日時": datetime.now().strftime("%Y-%m-%d %H:%M"),
            "モデル": await backend.model_name(),
            "反復回数": args.reps,
            "事前の文脈の関数の数": args.context_functions,
            "最大生成トークン数": args.max_tokens,
            "先行処理の設定": asdict(config),
        }
        results = await run_suite(
            backend,
            traces,
            contexts=args.context,
            reps=args.reps,
            context_functions=args.context_functions,
            config=config,
            max_tokens=args.max_tokens,
            on_result=progress,
        )
    finally:
        await backend.close()

    raw = {"meta": meta, "results": [asdict(r) for r in results]}
    (args.out / f"{args.name}.json").write_text(json.dumps(raw, ensure_ascii=False, indent=1))
    text = report(summarize(results), meta)
    (args.out / f"{args.name}.md").write_text(text)
    from .html_report import render_file  # imported here because html_report imports this module

    render_file(args.out / f"{args.name}.json")
    print("\n" + text)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:8089")
    parser.add_argument("--traces", type=Path, default=Path("traces"))
    parser.add_argument("--only", nargs="*", help="trace names to run")
    parser.add_argument("--context", nargs="+", choices=["warm", "cold"], default=["warm", "cold"])
    parser.add_argument("--context-functions", type=int, default=100)
    parser.add_argument("--reps", type=int, default=5)
    parser.add_argument("--max-tokens", type=int, default=32)
    parser.add_argument("--out", type=Path, default=Path("results"))
    parser.add_argument("--name", default="benchmark")
    asyncio.run(_run(parser.parse_args()))
