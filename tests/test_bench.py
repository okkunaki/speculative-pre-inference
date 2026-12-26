import pytest
from fakes import FakeBackend

from spi.bench import Result, percentile, report, run_suite, run_turn, summarize
from spi.session import Config
from spi.trace import build

HISTORY = [{"role": "system", "content": "ctx"}]
HEAD = "<system>ctx<user>"
FAST = Config(debounce_s=0.02)


def trace():
    ops = [{"paste": "one two "}, {"pause": 0.1}]
    return build({"name": "t", "description": "d", "ops": ops})


def test_b01_percentile():
    assert percentile([10, 20, 30, 40], 50) == 25
    assert percentile([10, 20, 30, 40], 95) == pytest.approx(38.5)
    assert percentile([7], 95) == 7


async def test_b02_speculative_warm_turn():
    backend = FakeBackend()
    result = await run_turn(
        backend, HISTORY, trace(), context="warm", mode="speculative", config=FAST
    )
    starts = backend.names("start")
    assert starts[0].startswith("reset ")
    assert starts[1] == HEAD
    assert starts[-1] == HEAD + "one two"
    assert backend.events[-1][0] == "generate"
    assert result.answer == "ok"
    assert 0 <= result.ttft_ms <= result.e2e_ms
    assert result.total_processed == sum(map(len, starts[2:]))  # after reset and warm-up
    assert result.launched >= 1


async def test_b03_baseline_turn_does_not_speculate():
    backend = FakeBackend()
    result = await run_turn(backend, HISTORY, trace(), context="cold", mode="baseline", config=FAST)
    starts = backend.names("start")
    assert len(starts) == 1 and starts[0].startswith("reset ")
    assert result.launched == 0


async def test_b04_suite_covers_all_conditions():
    backend = FakeBackend()
    seen = []
    results = await run_suite(
        backend,
        [trace()],
        contexts=["warm", "cold"],
        reps=2,
        context_functions=2,
        config=FAST,
        on_result=seen.append,
    )
    assert results == seen
    keys = {(r.context, r.mode, r.rep) for r in results}
    assert len(keys) == len(results) == 8
    prompts = backend.names("generate")
    assert len(set(prompts)) == 4  # each baseline/speculative pair shares one history
    assert all(prompts.count(p) == 2 for p in prompts)


def result(mode, rep, **kw):
    base = {
        "trace": "t",
        "context": "warm",
        "mode": mode,
        "rep": rep,
        "ttft_ms": 1000,
        "e2e_ms": 2000,
        "cached_tokens": 0,
        "processed_tokens": 500,
        "total_processed": 500,
        "answer": "a",
    }
    return Result(**(base | kw))


def test_b05_summarize():
    rows = summarize(
        [
            result("baseline", 0),
            result("baseline", 1),
            result(
                "speculative",
                0,
                ttft_ms=100,
                e2e_ms=1100,
                processed_tokens=10,
                total_processed=600,
                launched=4,
                invalidated=1,
            ),
            result("speculative", 1, ttft_ms=300, total_processed=620, answer="b"),
        ]
    )
    assert len(rows) == 1
    row = rows[0]
    assert (row["context"], row["trace"], row["reps"]) == ("warm", "t", 2)
    assert row["baseline_ttft_p50"] == 1000
    assert row["speculative_ttft_p50"] == 200
    assert row["speculative_ttft_p95"] == pytest.approx(290)
    assert row["baseline_e2e_p50"] == 2000
    assert row["speculative_e2e_p50"] == 1550
    assert row["reuse_rate"] == 0.5
    assert row["extra_tokens"] == 110
    assert row["invalidation_rate"] == 0.25
    assert row["answer_match_rate"] == 0.5


def test_b06_report():
    rows = summarize([result("baseline", 0), result("speculative", 0, ttft_ms=100)])
    text = report(rows, {"model": "m", "reps": 1})
    assert "model" in text and "m" in text
    assert "| warm | t |" in text
    assert "1000" in text and "100" in text
