import json
import re
from dataclasses import asdict

from spi.bench import Result, summarize
from spi.html_report import html_report, render_file


def results(trace="paste", context="warm", base=4000, spec=100, extra=10):
    common = {
        "trace": trace,
        "context": context,
        "rep": 0,
        "e2e_ms": 5000,
        "cached_tokens": 0,
        "processed_tokens": 500,
        "answer": "a",
    }
    return [
        Result(**common, mode="baseline", ttft_ms=base, total_processed=500),
        Result(**common, mode="speculative", ttft_ms=spec, total_processed=500 + extra),
    ]


def rows(*groups):
    return summarize([r for group in groups for r in group])


def two_contexts():
    return rows(results(context="warm"), results(context="cold", base=8000, spec=2000))


def bars(text, chart):
    return [float(x) for x in re.findall(rf'data-chart="{chart}" style="--v:([0-9.]+)"', text)]


def test_h01_document_and_conditions():
    text = html_report(two_contexts(), {"モデル": "some-model"}, [])
    assert text.startswith("<!doctype html>")
    assert "</html>" in text
    assert "some-model" in text


def test_h02_chart_per_context():
    text = html_report(two_contexts(), {}, [])
    assert 'data-context="warm"' in text and 'data-context="cold"' in text
    for value in ("4.00 秒", "0.10 秒", "8.00 秒", "2.00 秒"):
        assert value in text
    assert "通常方式" in text and "先行処理" in text


def test_h03_shared_scale():
    text = html_report(two_contexts(), {}, [])
    assert bars(text, "ttft") == [0.5, 0.0125, 1.0, 0.25]


def test_h04_table():
    text = html_report(two_contexts(), {}, [])
    table = text[text.index("<table") : text.index("</table>")]
    assert table.count("<tr>") == 3
    for header in (
        "TTFT p50",
        "TTFT p95",
        "E2E p50",
        "再利用成功率",
        "追加トークン",
        "無効化率",
        "回答一致率",
    ):
        assert header in table
    assert "100%" in table and "+10" in table


def test_h05_notes_and_escaping():
    text = html_report(rows(results(trace="<b>x</b>")), {"k": "<script>"}, ["A & B", "second"])
    assert "<p>A &amp; B</p>" in text and "<p>second</p>" in text
    assert "<b>x</b>" not in text and "&lt;b&gt;x&lt;/b&gt;" in text
    assert "<script>" not in text


def test_h06_self_contained():
    text = html_report(two_contexts(), {}, [])
    assert not re.search(r"<(script|link|img)\b", text)
    assert "@import" not in text
    assert "prefers-color-scheme: dark" in text


def test_h07_negative_extra_tokens():
    text = html_report(rows(results(extra=-3)), {}, [])
    assert bars(text, "extra") == [0.0]
    assert "-3" in text


def test_h08_render_file(tmp_path):
    source = tmp_path / "run.json"
    raw = {"meta": {"モデル": "m"}, "results": [asdict(r) for r in results()]}
    source.write_text(json.dumps(raw))
    notes = tmp_path / "notes.txt"
    notes.write_text("first\n\nsecond\n")
    output = render_file(source, notes)
    assert output == tmp_path / "run.html"
    assert "<p>first</p>" in output.read_text() and "<p>second</p>" in output.read_text()


def test_h09_japanese_trace_label():
    text = html_report(rows(results(trace="ja-paste-then-ask")), {}, [])
    assert "コードを貼って質問する（日本語入力）" in text


def test_h10_note_headings():
    text = html_report(two_contexts(), {}, ["## Why", "because", "## Then"])
    assert "<h2>Why</h2><p>because</p><h2>Then</h2>" in text
    assert "<h2>考察</h2>" not in text


def test_h11_nested_condition():
    text = html_report(two_contexts(), {"settings": {"a": 1, "b": True}}, [])
    assert "settings: a=1、b=True" in text


def test_h12_context_wording():
    text = html_report(two_contexts(), {}, [])
    assert "事前の文脈" in text
    assert "会話履歴は" not in text
