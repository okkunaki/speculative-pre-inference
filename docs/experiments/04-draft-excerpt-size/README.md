# 予備実験 4 の測定用コード

結果と条件は [予備実験 4](../04-draft-excerpt-size.md) にある。

| ファイル | 内容 |
| --- | --- |
| `fixture.py` | 実験用の会話と問いを `mod/hooks/data.ts` に書き出す |
| `check.mjs` | 抜粋の文字数と、答えのある位置を確かめる（モデルを呼ばない） |
| `mod/` | `$.model.stream` を 20 回呼んで時間を測る mod |
| `results.json` | 2026-12-29 の測定の生データ（返答の本文を含む） |

`mod/hooks/` の `ask.ts`、`excerpt.ts`、`stream.ts` は、測定時点の `mods/draft-preview/` の複製。同じ条件で測り直すために、mod が変わっても更新しない。

## 実行

このディレクトリで実行する。Node.js は TypeScript をそのまま読み込める版が必要（24.22.1 で確認）。

```bash
python3 fixture.py mod/hooks/data.ts
node check.mjs
claude -p "/measure new-results.json dry" --plugin-dir mod --no-session-persistence < /dev/null
claude -p "/measure new-results.json" --plugin-dir mod --no-session-persistence < /dev/null
```

`dry` を付けるとモデルを呼ばない。最後のコマンドは Haiku を 20 回呼び、利用枠を使う。
