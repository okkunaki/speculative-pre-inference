# 設計 05：最小の Web チャット

## 目的

実際に入力しながら、先行読み込みの効果を体感・確認できる画面。単一ユーザー・単一セッション（仕様書 4 章）。

## 構成

`spi.web`：Starlette アプリ。`create_app(backend, config=None, system_prompt=...)`

- `GET /`：`static/index.html`
- `WS /ws`：1 接続 = 1 会話

## メッセージ（JSON）

| 向き | 内容 | 意味 |
| --- | --- | --- |
| → | `{"type": "input", "text": ...}` | 入力欄の全文 |
| → | `{"type": "submit", "text": ...}` | 送信 |
| → | `{"type": "mode", "speculate": false}` | 先行処理の切り替え（体感の比較用） |
| ← | `{"type": "token", "text": ...}` | 回答の断片 |
| ← | `{"type": "done", "ttft_ms", "cached_tokens", "processed_tokens", "metrics"}` | 回答の終了 |
| ← | `{"type": "error", "message": ...}` | 失敗 |

## 挙動

- 接続時とターン終了時に新しい `Session` を開き、コンテキストを先に読み込む。
- 回答が終わると、質問と回答を会話履歴に加える。失敗したターンは加えない。
- 回答の生成中も入力を受け付ける。生成中の入力は、次のターンの入力として回答の終了後に扱う。
- `mode` を受けると、現在のターンの `Session` を作り直す。入力中の文字は次の `input` で反映される。
- 回答の生成中の `submit` と `mode` は `error` にする。
- 切断したら `Session.close()` を呼ぶ。
- サーバーは `127.0.0.1` だけで待ち受ける。認証がないため外部に公開しない。
- 他サイトのページから接続できないように、`Origin` がローカルでない WebSocket は拒否する。
- 回答は `textContent` で表示し、HTML として解釈しない。

## 画面

システムプロンプトの指定はコマンドライン（`--context-file`）で行い、画面は入力欄・会話・ターンごとの指標だけにする。日本語入力の変換中の文字は送らない。
