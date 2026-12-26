# 設計 03：llama-server アダプタ

## 目的

`Backend` を llama-server の HTTP API で実装する。llama-server を知っているのはこのモジュールだけにする。挙動の前提は[実験 01](../experiments/01-llama-server.md)。

## インターフェース

`spi.llama.LlamaServerBackend(base_url="http://127.0.0.1:8089", slot=0, transport=None)`

`transport` はテストで通信を差し替えるためのもの。

| メソッド | API | 内容 |
| --- | --- | --- |
| `render` | `POST /apply-template` | サーバーのチャットテンプレートで描画する |
| `prefill` | `POST /completion`、`n_predict: 0` | KV キャッシュに読み込み、`Stats` を返す |
| `generate` | `POST /completion`、`stream: true` | 断片を順に返し、最後の断片に `Stats` を付ける |
| `model_name` | `GET /v1/models` | レポートに記録するモデル名 |
| `close` | － | 接続を閉じる |

## 共通の指定

- `cache_prompt: true` と `id_slot` を指定し、常に同じスロットのキャッシュを使う。
- 生成は `temperature: 0` と固定の `seed`。通常方式との出力比較のため。
- `Stats` は `timings` の `cache_n`、`prompt_n`、`prompt_ms` から作る。

## 中断とエラー

- 中断は asyncio のタスクを取り消す。接続が閉じ、サーバーは処理中のバッチの後で止まる。
- HTTP エラーとストリーム内の `error` は例外にする。扱いは `Session` が決める。
