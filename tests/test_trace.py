from pathlib import Path

import pytest

from spi.trace import build, load, synthetic_code

TRACES = Path(__file__).parent.parent / "traces"


def make(*ops):
    return build({"name": "t", "description": "d", "ops": list(ops)})


def test_r01_type():
    trace = make({"type": "abc", "cps": 2})
    assert [(e.t, e.text) for e in trace.events] == [(0.5, "a"), (1.0, "ab"), (1.5, "abc")]
    assert trace.submit_at == 1.5


def test_r02_paste_pause_replace():
    trace = make({"paste": "hello world"}, {"pause": 2}, {"replace": ["world", "there"]})
    assert [(e.t, e.text) for e in trace.events] == [(0.0, "hello world"), (2.0, "hello there")]
    assert make({"paste": "x"}, {"pause": 3}).submit_at == 3
    assert trace.final_text == "hello there"


@pytest.mark.parametrize("op", [{"replace": ["missing", "x"]}, {"dance": 1}])
def test_r03_invalid_ops(op):
    with pytest.raises(ValueError):
        make({"paste": "abc"}, op)


def test_r04_paste_code():
    code = make({"paste_code": 3}).final_text
    assert code.count("def ") == 3
    assert code == synthetic_code(3)


def test_r05_shipped_traces():
    traces = [load(path) for path in sorted(TRACES.glob("*.json"))]
    assert len(traces) >= 6
    assert len({t.name for t in traces}) == len(traces)
    assert all(t.final_text for t in traces)


def test_r06_japanese_counterparts():
    traces = {t.name: t for t in map(load, sorted(TRACES.glob("*.json")))}
    english = [name for name in traces if not name.startswith("ja-")]
    for name in english:
        japanese = traces[f"ja-{name}"]
        assert any("ぁ" <= char <= "ん" for char in japanese.final_text), name
        assert len(japanese.events) > 1, name


@pytest.mark.parametrize("name", ["06-edit-before-send", "16-ja-edit-before-send"])
def test_r07_edit_before_send_changes_only_the_end(name):
    before, after = (event.text for event in load(TRACES / f"{name}.json").events[-2:])
    assert before != after
    assert after.startswith(before[:-100])


def test_r08_recorded_events():
    trace = build(
        {"name": "t", "description": "d", "events": [[0, "a"], [0.5, "ab"]], "submit_at": 2}
    )
    assert [(e.t, e.text) for e in trace.events] == [(0, "a"), (0.5, "ab")]
    assert (trace.submit_at, trace.final_text) == (2, "ab")


@pytest.mark.parametrize(
    ("events", "submit_at"),
    [([[1, "a"], [0.5, "b"]], 2), ([[0, "a"], [3, "b"]], 2), ([[-1, "a"]], 2), ([], 2)],
)
def test_r09_invalid_events(events, submit_at):
    with pytest.raises(ValueError):
        build({"name": "t", "description": "d", "events": events, "submit_at": submit_at})
