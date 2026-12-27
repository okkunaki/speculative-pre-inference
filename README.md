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

ターミナル版 Claude Code で、プロンプトを書いている途中に、回答の下書きを入力欄の上に表示する mod です。送信前に回答の見当がつくので、書き足す点に気づいたり、下書きで用が足りれば送信をやめたりできます。

```text
下書き 1/20（入力 21 文字）・1.6 秒で生成（実際の回答とは違うことがあります）
境界値の扱いが原因です。
空の入力のときに添字が -1 になるので、先に長さを確かめます。
> この関数が空の入力で落ちる原因は何ですか？
```

llama.cpp は使いません。下書きは、Claude Code にログインしているアカウントで作ります。API キーの設定は要りません。

### 使い方

mod に対応した版のターミナル版 Claude Code が必要です（2.1.358 で確認。2.1.221 は未対応）。このリポジトリを clone して、mod を指定して起動します。

```bash
claude --plugin-dir mods/draft-preview
```

別のプロジェクトで使うときは、そのプロジェクトのディレクトリで絶対パスを指定します。

```bash
claude --plugin-dir /path/to/speculative-pre-inference/mods/draft-preview
```

起動後、入力欄で次のコマンドを実行します。初期状態は off で、起動するたびに off に戻ります。

| コマンド | 動き |
| --- | --- |
| `/draft on` | 下書きを表示する |
| `/draft off` | 下書きを止める |
| `/draft` | 現在の状態を表示する |

### 動き

- 入力が 1 秒止まると、下書きを作ります。10 文字未満の入力と、`/` や `!` で始まる入力では作りません。
- 作成中に続きを打った場合は、完了を待って最新の内容で作り直します。途中を書き換えた場合は中断します。
- 下書きと同じ内容を送信すると、本物の回答が終わるまで下書きを残します。
- 送信せずに入力欄を空にすると、下書きは消えます。
- 1 つのプロンプトで作るのは 20 回までです。送信すると回数は戻ります。
- 会話の情報だけでは答えられない場合は、下書きを出さず、その旨を表示します。
- 会話の最初のやり取りが終わるまでは作れません。

### 使う前に

- **送信していない入力も API に送られます。** 秘密の値を貼り付ける前に `/draft off` にしてください。
- 下書きはツールを使いません。ファイルを読んだりコマンドを実行したりせず、会話にある内容だけから作るため、実際の回答とは違うことがあります。
- 下書き 1 回ごとに料金（定額プランでは利用枠）がかかります。会話と同じモデルで会話全体をキャッシュから読むため、会話が長いほど高くなります。約 13 万トークンの会話と Sonnet で、1 回約 0.015 ドル（API 料金換算）、表示まで 1.4〜1.8 秒でした。

### 今後の変更

下書きを Haiku と直近の会話で作る、書いた順に表示する、下書きをそのまま回答にできる設定を追加する、などを予定しています。内容は [設計 09](docs/design/09-draft-timing.md) にあります（未実装）。現在の仕様は [設計 08](docs/design/08-draft-preview.md) です。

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
