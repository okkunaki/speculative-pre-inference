from spi.recorder import Recorder
from spi.trace import load


class Clock:
    now = 100.0

    def __call__(self):
        return self.now


def make(tmp_path):
    clock = Clock()
    return clock, Recorder(tmp_path / "rec", clock=clock)


def type_at(clock, recorder, *steps):
    for wait, text in steps:
        clock.now += wait
        recorder.input(text)


def events(path):
    return [(e.t, e.text) for e in load(path).events]


def test_c01_writes_a_loadable_trace(tmp_path):
    clock, recorder = make(tmp_path)
    type_at(clock, recorder, (5, "a"), (0.5, "ab"))
    clock.now += 1.5
    path = recorder.submit("ab")
    assert events(path) == [(0, "a"), (0.5, "ab")]
    assert load(path).submit_at == 2.0


def test_c02_skips_leading_blank_and_repeats(tmp_path):
    clock, recorder = make(tmp_path)
    type_at(clock, recorder, (0, ""), (1, "  "), (1, "a"), (1, "a"), (1, "ab"))
    assert events(recorder.submit("ab")) == [(0, "a"), (2, "ab")]


def test_c03_submitted_text_is_the_last_event(tmp_path):
    clock, recorder = make(tmp_path)
    type_at(clock, recorder, (0, "a"))
    clock.now += 2
    assert events(recorder.submit("abc")) == [(0, "a"), (2, "abc")]


def test_c04_caps_idle_time(tmp_path):
    clock, recorder = make(tmp_path)
    type_at(clock, recorder, (0, "a"), (600, "ab"))
    clock.now += 600
    trace = load(recorder.submit("ab"))
    assert [e.t for e in trace.events] == [0, 60]
    assert trace.submit_at == 120


def test_c05_one_file_per_turn(tmp_path):
    clock, recorder = make(tmp_path)
    type_at(clock, recorder, (0, "a"))
    first = recorder.submit("a")
    type_at(clock, recorder, (30, "b"))
    second = recorder.submit("b")
    assert first != second
    assert events(second) == [(0, "b")]
    assert load(first).name != load(second).name
