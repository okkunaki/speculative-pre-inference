# テスト項目 03：llama-server アダプタ

## 単体テスト（`tests/test_llama.py`、通信は差し替え）

| ID | 条件 | 期待結果 |
| --- | --- | --- |
| A01 | `render` | 会話を `/apply-template` に送り、`prompt` を返す |
| A02 | `prefill` | `n_predict: 0`、`cache_prompt: true`、`id_slot` を送り、`Stats` を返す |
| A03 | `generate` | ストリームの断片を順に返し、最後にだけ `Stats` が付く |
| A04 | ストリーム内の `error` | 例外 |
| A05 | HTTP エラー | 例外 |
| A06 | `model_name` | 読み込まれているモデル名を返す |

## 結合テスト（`tests/test_integration.py`、実サーバーが必要）

| ID | 条件 | 期待結果 |
| --- | --- | --- |
| I01 | 先行読み込みの後に生成 | 先行分のほぼ全部が `cached_tokens` になる |
| I02 | 長い先行読み込みを中断して短い要求 | 全体を読み込む時間より大幅に早く返る |
| I03 | 先行処理ありとなしで同じ入力 | 回答が一致する（`temperature: 0`） |
