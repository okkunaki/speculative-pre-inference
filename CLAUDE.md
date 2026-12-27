# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

プロンプトの入力中に LLM の prefill を先に進め、送信から回答開始までの時間(TTFT)を短くする実験的な実装。送信前に回答は生成しない。仕様は `docs/spec.md`、決定事項は `docs/decisions.md`。

## コマンド

```bash
uv sync
uv run pytest                                # 単体テスト(モデル不要、1 件 10 秒でタイムアウト)
uv run pytest tests/test_session.py -k s01   # 1 件だけ実行。テスト名は項目 ID を含む
uv run pytest -m integration                 # scripts/serve.sh の起動が必要
uv run ruff check . && uv run ruff format --check .

scripts/serve.sh                             # llama-server を 127.0.0.1:8089 で起動
uv run spi-web                               # http://127.0.0.1:8765
uv run spi-web --record recordings           # 入力をトレースとして記録
uv run spi-bench --only <トレースの name> --context warm --reps 1
uv run python -m spi.html_report results/qwen3-8b.json --notes results/qwen3-8b.notes.txt
```

`spi-bench` の出力先は `--out`(既定 `results/`)と `--name`(既定 `benchmark`)。`results/qwen3-8b.*` はコミット済みの報告なので、上書きする場合は意図して指定する。

## 構造

中心は `session.py` の `Session` で、1 ターンにつき 1 インスタンス。推論側は `backend.py` の `Backend` プロトコル(`render`、`prefill`、`generate`)だけを通して使う。llama-server を知っているのは `llama.py` のみで、単体テストは `tests/fakes.py` の代役を使う。`web.py`(対話)と `bench.py`(トレース再生)は、同じ `Session` を動かす。

先行処理の流れ:

1. `on_input` は、入力が止まるか(`debounce_s`)大きく増える(`growth_chars`)と読み込みを始める。
2. 送るのは `text.py` の `stable_prefix` で打ちかけの末尾を除いた部分。`render_head()` が返す会話履歴部分の後ろに付ける。
3. 実行中の内容の延長なら完了を待って最新を送り、分岐していれば中断する。この判定は編集の時点ではなく、次に読み込みを始める時点で行う。
4. `submit` は、実行中の内容が確定入力の接頭辞なら完了を待ち、違えば中断して、全文で生成する。

守ること:

- 先行して読み込む文字列は、最終プロンプトの接頭辞でなければ再利用されない。`render_head` は番兵文字列でチャットテンプレートを分割している。
- 先行処理の失敗で通常の生成経路を壊さない。

## llama-server の前提

実験は `scripts/serve.sh` のフラグに依存する。根拠は `docs/experiments/01-llama-server.md`。

- `-np 1`:スロットは 1 つで、全リクエストが同じキャッシュを使う。1 人で使う前提。
- `-b 256`:中断は処理中のバッチが終わるまで効かない。
- `-cram 0`:測定の間でキャッシュを持ち越さない。
- `--metrics`:中断した分を含む処理トークン数を、ベンチマークが読む。

中断は HTTP 接続を閉じることで行う。

## ベンチマークとトレース

- `baseline` と `speculative` の違いは `Config.enabled` のみ。`warm` は会話履歴を読み込み済み、`cold` は未読み込み。
- 再生は実時間なので、スリープや他の重い処理が数値に影響する。
- `traces/` は操作の列(`ops`)、`--record` の出力は時刻付きの入力(`events`)。
- `replace` は最初の一致だけを置き換える。`paste_code` のコードに同じ語があると、意図と違う場所が変わる。

## 開発の進め方

- `docs/development-process.md` の TDD に従う。設計書は `docs/design/`、テスト項目書は `docs/tests/`。赤は `test:`、緑は `feat:` か `fix:` で別々にコミットする。
- `develop` に直接コミットする。push は指示があったときだけ。意図の違う変更は別のコミットにする。
- 文書は日本語、コードのコメントとコミットメッセージは英語。
- 図表を含むレポートは HTML で作る。
- このリポジトリは公開されている。`recordings/` はユーザーが実際に打った入力とその測定結果なので、内容をコミットしない。
