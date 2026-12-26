# 設計 07：入力の記録と再生

## 目的

作り物のトレースでは、実際の打ち方や送るまでの間が分からない。Web チャットでの入力を記録し、同じ測定にかける。

## 記録の扱い

入力には私的な内容が含まれうる。記録と、その測定結果（回答を含む）は `recordings/` に置き、Git の対象にしない。記録は `--record` を指定したときだけ行う。

## トレース形式の追加（`spi.trace`）

```json
{"name": "rec-...", "description": "...", "events": [[0.0, "こ"], [0.8, "この関数"]], "submit_at": 2.1}
```

`events` は `[秒, 入力欄の全文]` の列。時刻は 0 以上で減らない。`submit_at` は最後の時刻以上。満たさなければ `ValueError`。

## 記録（`spi.recorder.Recorder`）

```python
Recorder(directory, clock=time.monotonic, max_gap=60.0)
  input(text)          # 入力欄の全文を受け取る
  submit(text) -> Path # 1 ターン分をトレースとして書き出し、次のターンに備える
```

- 時刻 0 は、そのターンで最初に空でない入力があった時。
- 直前と同じ内容は記録しない。
- 送信した全文が最後の記録と違えば、送信時刻の入力として加える。
- 60 秒を超える無操作は 60 秒に縮める（離席の時間を再生しないため）。
- ファイル名は日時と連番で、重複しない。

## Web チャット

`create_app(..., record_dir=None)`、`spi-web --record recordings`。

- 受け付けた `input` と `submit` を記録する。回答の生成中の入力も、届いた時刻で次のターンに記録する。
- 拒否した `submit` は区切りにしない。
- 記録に失敗してもチャットは続ける。

## 再生

`spi-bench --traces recordings --out recordings/results --name recorded`

各ターンは、他のトレースと同じ合成の文脈に対して独立に再生する。Web チャットで行った会話の履歴は再生しない。
