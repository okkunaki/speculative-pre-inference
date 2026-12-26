# 設計 06：HTML 結果レポート

## 目的

ベンチマーク結果を、グラフを含む 1 つの HTML ファイルにする。測定は時間がかかるので、保存した生データ（JSON）から作り直せるようにする。

## インターフェース

`spi.html_report`

```python
html_report(rows: list[dict], meta: dict, notes: list[str]) -> str   # rows は summarize() の出力
render_file(results_json: Path, notes_file: Path | None = None) -> Path   # 同じ場所に .html を書く
```

`uv run python -m spi.html_report results/<name>.json [--notes <file>]`

`spi-bench` も実行の最後に同じ HTML を出力する。

## 内容

1. 測定条件（入れ子の設定は `名前=値` の並びにする）
2. 考察（`notes`。1 要素が 1 段落。データに依存する文章はコードに持たせない。`## ` で始まる段落は見出しになる）
3. TTFT p50 の棒グラフ。履歴の条件ごとに、トレース別の「通常方式」「先行処理」を並べる。全条件で同じ目盛りにする。p95 はマウスを乗せると表示する
4. 追加で計算したトークン数の棒グラフ
5. 全指標の表
6. 用語。測定で与えた文脈は合成コードだけなので、「会話履歴」とは書かない

## 表現

- 外部の CSS やスクリプトを読み込まない。単体で開ける。
- 明暗の両テーマに対応する。
- 色は検証済みの 2 色（青：通常方式、橙：先行処理）。色だけに頼らず、凡例、系列名、値を併記する。
- 値はすべて HTML エスケープする。
