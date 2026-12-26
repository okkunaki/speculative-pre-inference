# テスト項目 04：トレース再生と評価

対象：`tests/test_trace.py`、`tests/test_bench.py`（モデル不要）

| ID | 条件 | 期待結果 |
| --- | --- | --- |
| R01 | `type` | 1 文字ごとのイベントになり、間隔は `1/cps` |
| R02 | `paste`、`pause`、`replace` | 全文と時刻が正しい。送信時刻は全操作の終了時 |
| R03 | 存在しない文字列の `replace`、未知の操作 | `ValueError` |
| R04 | `paste_code` | 指定数の関数を含み、毎回同じ内容 |
| R05 | `traces/` の全ファイル | 読み込めて、名前が重複せず、最終入力が空でない |
| A07 | `processed_total` | `/metrics` の値を整数で返す |
| B01 | `percentile` | 線形補間。1 件ならその値 |
| B02 | `run_turn`（先行、`warm`） | スロット初期化 → `head` の読み込み → 先行処理 → 生成の順。TTFT と回答を記録する |
| B03 | `run_turn`（通常） | 送信前に入力の先行処理をしない |
| B04 | `run_suite` | 条件の全組み合わせを実行し、組の 2 方式は同じ履歴を使う |
| B05 | `summarize` | TTFT、再利用成功率、追加トークン、無効化率、回答一致率が定義どおり |
| B06 | `report` | 条件ごとの行を持つ Markdown の表と、測定条件を出力する |
