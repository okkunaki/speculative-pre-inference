# Speculative Pre-Inference

プロンプトの入力中に LLM の読み込み（prefill）を先に進め、送信から回答開始までの時間を短くする実験的な実装です。長い入力・長いコンテキスト（コーディングエージェント）を対象にしています。

仕様は [docs/spec.md](docs/spec.md) にあります。

## 仕組み

1. 入力が止まるか、大きく増えた時点で、会話履歴と入力の途中までを KV キャッシュに読み込む。
2. 入力の途中を直した場合は、実行中の先行処理を中断してやり直す。
3. 送信されたら、実際の入力で通常どおり生成する。一致する接頭辞はキャッシュが再利用される。

llama.cpp を使うこの実装は、送信前に回答を生成しません。別の試みとして、Claude Code で送信前に回答の下書きを見せる mod があります（[下記](#claude-code-の下書き-mod)）。

## 準備

必要なもの：[llama.cpp](https://github.com/ggml-org/llama.cpp) と [uv](https://docs.astral.sh/uv/)。

```bash
brew install llama.cpp
uv sync
```

## 使い方

まず推論サーバーを起動します。初回はモデル（約 5GB）をダウンロードします。

```bash
scripts/serve.sh
```

別のターミナルで、Web チャットまたはベンチマークを実行します。

```bash
uv run spi-web                                  # http://127.0.0.1:8765
uv run spi-web --context-file path/to/code.py   # 長いコンテキストを付ける
uv run spi-bench                                # results/ に出力
```

Web チャットには認証がないため、`127.0.0.1` だけで待ち受けます。

実際の打ち方で測るには、入力を記録して再生します。記録は `recordings/`（Git の対象外）に保存します。

```bash
uv run spi-web --record recordings
uv run spi-bench --traces recordings --out recordings/results --name recorded
```

## Claude Code の下書き mod

ターミナル版 Claude Code で、入力中の文章から作った回答の下書きを入力欄の上に表示します。llama.cpp は使いません。mod に対応した Claude Code が必要です（2.1.358 で確認。2.1.221 は未対応）。

```bash
claude --plugin-dir mods/draft-preview
```

起動後に `/draft on` で有効にします。初期状態は off です。

- 有効な間は、**送信していない入力も API に送られます**。秘密の値を貼り付ける前に `/draft off` にしてください。
- 下書きは入力が 1 秒止まると作ります。最初のやり取りが終わるまでは作れません。
- 下書きはツールを使わず会話の内容だけから作るため、実際の回答とは違うことがあります。
- 1 回ごとに会話全体のキャッシュ読み込みと出力の料金（定額プランでは利用枠）がかかります。1 プロンプトにつき 10 回までで、送信すると回数は戻ります。使った回数は入力欄の上に表示します。

仕様は [docs/design/08-draft-preview.md](docs/design/08-draft-preview.md) にあります。

## 開発

テスト駆動で進めます。手順は [docs/development-process.md](docs/development-process.md) を参照してください。

```bash
uv run pytest                  # 単体テスト（モデル不要）
uv run pytest -m integration   # scripts/serve.sh の起動が必要
uv run ruff check . && uv run ruff format --check .
claude plugin test mods/draft-preview   # mod のテスト
```

## 構成

| パス | 内容 |
| --- | --- |
| `src/spi/session.py` | 先行処理の開始・中断と状態管理 |
| `src/spi/llama.py` | llama-server アダプタ |
| `src/spi/text.py` | 先行読み込みしてよい範囲の判定 |
| `src/spi/trace.py`、`src/spi/bench.py` | 入力トレースの再生と評価 |
| `src/spi/web.py` | Web チャット |
| `mods/draft-preview/` | Claude Code の下書き mod |
| `traces/` | 入力トレース |
| `docs/design/`、`docs/tests/` | 設計書とテスト項目書 |
| `results/` | ベンチマーク結果 |
