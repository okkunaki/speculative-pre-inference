"""Turn benchmark results into a self-contained HTML report with charts."""

from __future__ import annotations

import argparse
import json
from html import escape
from pathlib import Path

from .bench import Result, summarize

_CONTEXTS = {
    "warm": "warm：事前の文脈（参照コード）は読み込み済み（2 ターン目以降を想定）",
    "cold": "cold：事前の文脈は未読み込み（最初のターンを想定）",
}
_TRACES = {
    "short-question": "短い質問を打つ",
    "long-typed": "長めの依頼を打つ",
    "paste-then-ask": "コードを貼って質問する",
    "paste-and-send": "貼ってすぐ送る",
    "edit-beginning": "冒頭の指示を書き換える",
    "edit-before-send": "送信直前に直す",
    "churn": "何度も書き直す",
}
_MODES = {"baseline": "通常方式", "speculative": "先行処理"}
_GLOSSARY = {
    "warm / cold": "送信前の入力を打ち始める時点で、事前の文脈が KV キャッシュにある / ない。",
    "事前の文脈": "システムプロンプトとして与えた合成コード。過去の質問と回答は含まない。",
    "TTFT": "送信してから回答の最初の文字が出るまでの時間。主指標。",
    "E2E": "送信してから回答が終わるまでの時間。",
    "p50 / p95": "中央値と、遅い側の値。反復が少ないと p95 はほぼ最も遅い回の値になる。",
    "再利用成功率": "送信後に処理したトークンが通常方式より 16 以上少なかった回の割合。",
    "追加トークン": "通常方式より多く処理したトークン数。中断した先行処理の分も含む。",
    "無効化率": "起動した先行処理のうち、確定した入力と合わなくなった割合。",
    "回答一致率": "通常方式と回答が完全に一致した回の割合。",
}

_STYLE = """
:root { color-scheme: light dark; --page: #f6f6f5; --surface: #ffffff; --ink: #191919;
  --sub: #666666; --line: #dddddd; --baseline: #257de0; --speculative: #f47230; }
@media (prefers-color-scheme: dark) {
  :root { --page: #111111; --surface: #191919; --ink: #efefef; --sub: #9c9c9c;
    --line: #333333; --baseline: #338ced; --speculative: #e76624; } }
body { margin: 0; background: var(--page); color: var(--ink);
  font: 15px/1.7 system-ui, -apple-system, "Hiragino Sans", sans-serif; }
main { max-width: 960px; margin: 0 auto; padding: 24px 16px 64px; }
h1 { font-size: 1.5rem; margin: 0 0 8px; }
h2 { font-size: 1.15rem; margin: 36px 0 8px; }
h3 { font-size: .95rem; margin: 20px 0 4px; }
.sub { color: var(--sub); }
.card { background: var(--surface); border: 1px solid var(--line); border-radius: 10px;
  padding: 12px 16px; margin: 8px 0; }
.legend { display: flex; gap: 20px; }
.key { display: inline-block; width: 12px; height: 12px; border-radius: 3px; margin-right: 6px; }
.group { margin: 14px 0; }
.line { display: flex; align-items: center; gap: 8px; margin-top: 2px; }
.series { flex: 0 0 5em; color: var(--sub); font-size: .82rem; }
.track { flex: 1; display: flex; align-items: center; gap: 8px; min-width: 0;
  border-left: 1px solid var(--line); }
.bar { height: 14px; border-radius: 0 4px 4px 0; width: calc(var(--v) * (100% - 6.5rem)); }
.baseline { background: var(--baseline); }
.speculative { background: var(--speculative); }
.value { font-variant-numeric: tabular-nums; font-size: .85rem; white-space: nowrap; }
.scroll { overflow-x: auto; }
table { border-collapse: collapse; width: 100%; font-size: .78rem;
  font-variant-numeric: tabular-nums; }
th, td { border-bottom: 1px solid var(--line); padding: 5px 4px; text-align: right; }
td { white-space: nowrap; }
td:nth-child(2) { white-space: normal; min-width: 7em; }
th:nth-child(-n+2), td:nth-child(-n+2) { text-align: left; }
dt { font-weight: 600; } dd { margin: 0 0 8px; color: var(--sub); }
"""


def _seconds(ms: float) -> str:
    return f"{ms / 1000:.2f} 秒"


def _trace(name: str) -> str:
    base = name.removeprefix("ja-")
    suffix = "（日本語入力）" if base != name else ""
    return escape(_TRACES.get(base, base) + suffix)


def _line(chart: str, css: str, series: str, share: float, label: str, title: str = "") -> str:
    return (
        f'<div class="line" title="{escape(title)}"><span class="series">{series}</span>'
        f'<span class="track"><span class="bar {css}" data-chart="{chart}" '
        f'style="--v:{share:.4f}"></span><span class="value">{label}</span></span></div>'
    )


def _ttft_charts(rows: list[dict]) -> str:
    longest = max((row[f"{mode}_ttft_p50"] for row in rows for mode in _MODES), default=0) or 1
    legend = "".join(
        f'<span><span class="key {mode}"></span>{label}</span>' for mode, label in _MODES.items()
    )
    parts = [f'<div class="legend">{legend}</div>']
    for context in dict.fromkeys(row["context"] for row in rows):
        parts.append(f'<div class="card" data-context="{escape(context)}">')
        parts.append(f"<h3>{escape(_CONTEXTS.get(context, context))}</h3>")
        for row in (r for r in rows if r["context"] == context):
            parts.append(f'<div class="group"><div>{_trace(row["trace"])}</div>')
            for mode, label in _MODES.items():
                p50, p95 = row[f"{mode}_ttft_p50"], row[f"{mode}_ttft_p95"]
                title = f"{label}：p50 {_seconds(p50)} / p95 {_seconds(p95)}"
                parts.append(_line("ttft", mode, label, p50 / longest, _seconds(p50), title))
            parts.append("</div>")
        parts.append("</div>")
    return "".join(parts)


def _extra_chart(rows: list[dict]) -> str:
    largest = max((row["extra_tokens"] for row in rows), default=0)
    largest = max(largest, 1)
    parts = ['<div class="card">']
    for row in rows:
        extra = row["extra_tokens"]
        parts.append(f'<div class="group"><div>{_trace(row["trace"])}</div>')
        share = max(extra, 0) / largest
        parts.append(_line("extra", "speculative", escape(row["context"]), share, f"{extra:+,.0f}"))
        parts.append("</div>")
    return "".join(parts) + "</div>"


def _table(rows: list[dict]) -> str:
    headers = [
        "文脈",
        "トレース",
        "TTFT p50（通常 → 先行）",
        "TTFT p95（通常 → 先行）",
        "E2E p50（通常 → 先行）",
        "再利用成功率",
        "追加トークン",
        "無効化率",
        "回答一致率",
    ]
    lines = ["<tr>" + "".join(f"<th>{h}</th>" for h in headers) + "</tr>"]
    for row in rows:
        cells = [escape(row["context"]), _trace(row["trace"])]
        cells += [
            f"{_seconds(row[f'baseline_{key}'])} → {_seconds(row[f'speculative_{key}'])}"
            for key in ("ttft_p50", "ttft_p95", "e2e_p50")
        ]
        cells += [
            f"{row['reuse_rate']:.0%}",
            f"{row['extra_tokens']:+,.0f}",
            f"{row['invalidation_rate']:.0%}",
            f"{row['answer_match_rate']:.0%}",
        ]
        lines.append("<tr>" + "".join(f"<td>{c}</td>" for c in cells) + "</tr>")
    return f'<div class="card scroll"><table>{"".join(lines)}</table></div>'


def _condition(value: object) -> str:
    if isinstance(value, dict):
        return "、".join(f"{k}={v}" for k, v in value.items())
    return str(value)


def html_report(rows: list[dict], meta: dict, notes: list[str]) -> str:
    conditions = "".join(
        f"<li>{escape(str(k))}: {escape(_condition(v))}</li>" for k, v in meta.items()
    )
    body = [
        "<h1>ベンチマーク結果</h1>",
        f'<ul class="sub">{conditions}</ul>',
    ]
    if notes and not notes[0].startswith("## "):
        body.append("<h2>考察</h2>")
    for note in notes:
        tag, text = ("h2", note[3:]) if note.startswith("## ") else ("p", note)
        body.append(f"<{tag}>{escape(text)}</{tag}>")
    glossary = "".join(f"<dt>{k}</dt><dd>{v}</dd>" for k, v in _GLOSSARY.items())
    body += [
        "<h2>回答が出始めるまでの時間（TTFT p50）</h2>",
        '<p class="sub">短いほど良い。全条件で同じ目盛り。行に重ねると p95 を表示する。</p>',
        _ttft_charts(rows),
        "<h2>追加で処理したトークン数</h2>",
        '<p class="sub">先行処理の代償。0 に近いほど無駄が少ない。</p>',
        _extra_chart(rows),
        "<h2>全指標</h2>",
        _table(rows),
        f"<h2>用語</h2><dl>{glossary}</dl>",
    ]
    return (
        '<!doctype html>\n<html lang="ja">\n<head>\n<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        f"<title>ベンチマーク結果</title>\n<style>{_STYLE}</style>\n</head>\n"
        f"<body>\n<main>\n{''.join(body)}\n</main>\n</body>\n</html>\n"
    )


def render_file(results_json: Path, notes_file: Path | None = None) -> Path:
    raw = json.loads(results_json.read_text())
    rows = summarize([Result(**result) for result in raw["results"]])
    notes = notes_file.read_text().split("\n\n") if notes_file else []
    output = results_json.with_suffix(".html")
    output.write_text(html_report(rows, raw["meta"], [n.strip() for n in notes if n.strip()]))
    return output


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("results", type=Path, help="JSON written by spi-bench")
    parser.add_argument("--notes", type=Path, help="commentary; blank lines separate paragraphs")
    args = parser.parse_args()
    print(render_file(args.results, args.notes))


if __name__ == "__main__":
    main()
