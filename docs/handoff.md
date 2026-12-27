# 引き継ぎ（2026-12-27 中断）

次に再開するときは、この文書と [設計 09](design/09-draft-timing.md) を読んでから始める。

## 状況

設計 09 の実装を開始し、途中で中断した。ブランチは `develop`、push はしていない。

## 終わったこと

### 実機確認（設計 09 の 5 点）：すべて成立

| 確認 | 結果 |
| --- | --- |
| Haiku の `stream` が分割で届く | 届く。最初の断片まで約 0.8〜1.0 秒 |
| 抜粋（約 6 千文字）で答えられるか | 最初の発話の内容と、読んだファイルの内容に答えた。約 1 秒。約 1 万トークンでは未測定 |
| 送信時の下書きが本物の回答と並行する | 並行する（約 0.8 秒で出て、本物の回答は 14 秒かかった） |
| `prompt.submit` で `$.ui.ask` を待てる | 待てる。Esc は例外になり、捕まえれば送信は続く |
| `turn.step` で下書きを返す | モデルを呼ばず（`usage` は null）、画面と履歴に残る。次の回答はその内容を知っている。最初のターンでも動く |

### 下書きの採用で使えるコード（確認済み）

- `prompt.submit`：`$.ui.ask(質問, [採用, 本物])` を `try` で囲む。採用なら `pending = { text: e.text }`。
- `turn.start`：`!e.agentId && e.text === pending.text` なら `pending.turnId = e.turnId`。
- `turn.step`（`async function*`）：`turnId` が一致し `index === 0` なら、`yield { kind: 'text', index: 0, text }` の後、`{ turnId, index, answer: text, toolUses: [], stopReason: 'end_turn', usage: null }` を返す。それ以外は `return yield* next(e)`。

### 実装

| コミット | 内容 |
| --- | --- |
| `7e2a291` | 会話の抜粋のテスト M40〜M49（赤） |
| `919a7fd` | `hooks/excerpt.ts`（緑、39 件成功）。壊し方 20 通りはすべて検出 |

`excerpt(rows)` は、まだ `register.tsx` から呼んでいない。

回数の上限は 20 回にした（赤と緑をコミット済み。19、21 に壊すと赤になる）。テスト項目書 08 の M17、M33、M34 の回数は古いままなので、項目書 09 で置き換える。

## 残り

各単位を「赤 → 緑 → 壊して赤を確認 → 戻して緑 → コミット」で進める。

1. **Haiku と抜粋への切り替え**：`$.model.fork` を `$.model.complete({ model: 'haiku', prompt, effort: 'low' })` にし、`excerpt(await $.session.messages())` を `<conversation>` として渡す。`MAX_CACHE_WRITE` の処理と `unforkable` の状態を消す（M20、M21 を置き換える）。`kit.ts` のモデルの代役を `model.complete` にし、`session.messages` の代役を足す。
2. **逐次表示**：`$.model.stream` にする。テストの代役では 1 回分にまとめて届くので、断片をつなぐ処理と `SKIP` の間は隠す処理を別ファイルの関数にして単体テストする。
3. **送信した瞬間の 1 回**。
4. **入力欄を空にした後も下書きを残し、回数を戻す**。
5. **`/draft keep on|off`**（`$.store` に保存）と下書きの採用。
6. テスト項目書 `docs/tests/09-draft-timing.md` を作る（M40〜M49 も載せる）。
7. 実機確認、README と `CLAUDE.md` の更新。

## 進め方の指定

- 並列にできる作業はサブエージェントに任せる。`register.tsx` の編集は順番に行う。
- 途中で残り時間を伝える。残りの見積もりは約 32 分。
- push はしない。コミット前に私的な情報がないか確認する。
