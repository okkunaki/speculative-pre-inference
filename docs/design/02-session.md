# 設計 02：セッション（Speculation Scheduler と State Manager）

## 目的

1 ターン分の入力を受け取り、先行読み込みの開始・継続・中断を決め、確定時に通常の経路で回答をストリーミングする（仕様書 2〜4 章）。

## インターフェース

`spi.backend`（型のみ）

```python
class Backend(Protocol):
    async def render(self, messages: list[Message]) -> str
    async def prefill(self, prompt: str) -> Stats          # 生成せず KV キャッシュに読み込む。中断可能
    def generate(self, prompt: str, max_tokens: int) -> AsyncIterator[Chunk]
```

`spi.session`

```python
Config(enabled=True, debounce_s=0.3, growth_chars=400, holdback=8, max_speculative_tokens=200_000)

Session(backend, history, config)
  await open()                       # 会話コンテキストを先に読み込む
  on_input(text)                     # 同期。すぐ戻る
  submit(text, max_tokens)           # 回答の非同期イテレータ
  await close()
  metrics                            # launched / completed / cancelled / failed / invalidated / speculative_tokens
```

## 先行読み込みするプロンプト

ユーザー入力の位置に番兵文字列を置いてテンプレートを描画し、番兵より前を `head` とする。先行読み込みは `head + stable_prefix(入力)`。確定時は実際の入力を描画し直すので、先行分がずれていても回答は変わらず、一致した接頭辞だけが再利用される。

描画結果に番兵が残らないテンプレートでは `head` を決められないため、先行処理を失敗として扱う。

## 開始条件

- 入力が `debounce_s` 秒止まったとき。
- 前回送った内容から `growth_chars` 文字以上増えたときは、待たずに開始する（貼り付けを想定）。

## 実行中の処理がある場合

同時に有効な先行処理は 1 つ。

| 新しい対象 | 動作 |
| --- | --- |
| 同じ内容 | 何もしない |
| 実行中の内容の延長 | 中断しない。完了後に最新の内容を送る |
| 分岐している（途中を修正した） | 中断して、すぐ新しい内容を送る |

## 確定

1. 以降の入力を受け付けない。待機中のタイマーを止める。
2. 実行中の内容が確定入力の接頭辞なら完了を待つ（無駄にならない）。分岐していれば中断する。
3. 実際の入力を描画して生成する。先行処理が失敗していても同じ経路になる（通常推論へのフォールバック）。

回答のイテレータが途中で閉じられたら、バックエンドの生成も閉じる。サーバーに不要な生成を続けさせないため。

## 安全性と上限

- 確定前に呼ぶのは `render` と `prefill` だけ。回答生成や副作用のある操作はしない。
- 古い処理が遅れて完了しても、新しい処理の状態を上書きしない。
- 先行処理の例外はログに残して数え、利用者には伝えない。
- 処理済みトークンが `max_speculative_tokens` に達したら、そのターンの新しい先行処理を止める。中断した処理のトークン数はクライアントから分からないため、上限には含まれない。

## 指標

`invalidated` は、送った先行内容のうち確定入力の接頭辞でなかったものの数。
