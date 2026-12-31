# 調査 7：ミューテーションテストの導入

2026-12-31。開発プロセスの「壊して確認」にミューテーションテストを入れるための下調べと、設計 10 での試行。

「壊して確認」は、手作業のミューテーションテストにあたる（[設計 08](../tests/08-draft-preview.md) では 54 通り）。新しく試したのは、規則に従って機械的に変異を作ることと、再実行できるようにすること。

## 目的

ミューテーションテストの使い方と、このリポジトリで使える道具を調べる。

## 用語

実装に小さな変更（変異体、mutant）を 1 つ入れてテストを実行する。テストが失敗すれば「検出した（killed）」、通れば「生き残った（survived）」。生き残った変異体は、テストの不足の候補になる。

変異体には、元と動作が同じで、どのテストでも検出できないもの（等価変異体）がある。Stryker は、確実に見つけて除く方法はないとしている（[Equivalent mutants](https://stryker-mutator.io/docs/mutation-testing-elements/equivalent-mutants/)）。

## 調べたこと

### Google の運用

[Practical Mutation Testing at Scale](https://homes.cs.washington.edu/~rjust/publ/practical_mutation_testing_tse_2021.pdf)（2021、本文の一部を確認）

- 対象は、変更した行のうちテストが通る行だけ。
- 変異体は 1 行に最大 1 個。テストを足す価値がない箇所（ログ出力、コレクションの初期容量など）には作らない。
- 変異の種類は 5 つ。算術演算子、論理演算子、関係演算子の置き換え、単項演算子の挿入、文やブロックの削除。
- 当初は、報告した変異体の 85% を開発者が「役に立たない」と判定した。
- 生き残った変異体の一部を、コードレビューの指摘として出す。
- 1 回の変更あたりの変異体の中央値は、抑制なし 820、1 行 1 個で 77、不要な箇所も除くと 7。

### 指標

Stryker の定義では、mutation score は検出数 ÷ 有効な変異体数（[Mutant states and metrics](https://stryker-mutator.io/docs/mutation-testing-elements/mutant-states-and-metrics/)）。

### LLM を使う方法

Meta の [ACH](https://arxiv.org/abs/2501.12862)（2025）は、懸念の説明文から LLM が変異体を作り、それを検出するテストを LLM が書く。等価変異体の LLM 判定は、前処理なしで適合率 0.79、再現率 0.47（検索の要約と要旨の範囲で確認）。

### Python の道具

[mutmut](https://mutmut.readthedocs.io/en/latest/) 3 は `pyproject.toml` の `[tool.mutmut]` で設定し、pytest を使う。変異体の名前で対象を絞れる（`mutmut run "my_module*"`）。`fork` が使える環境が前提。[cosmic-ray](https://qaskills.sh/blog/cosmic-ray-python-mutation-testing-guide) は任意のテストコマンドを使えるが、遅いという報告がある。

### TypeScript の道具

[StrykerJS](https://stryker-mutator.io/docs/stryker-js/configuration/) は、任意のコマンドを実行する command ランナーを持つ。変異体の切り替えは、環境変数をテストの実行環境に渡して行う（[mutation switching](https://stryker-mutator.io/blog/announcing-stryker-4-mutation-switching/)）。

## 実測：mod のテスト環境から環境変数が読めるか

条件：`claude` 2.1.358。`__STRYKER_ACTIVE_MUTANT__=7` を付けて `claude plugin test` を実行し、テストから `typeof globalThis.process` と `process.env` の値を確認した。

結果：`process` は `undefined` で、値は読めなかった。

## このリポジトリの規模

| 対象 | 行数 | テスト 1 回の時間 |
| --- | --- | --- |
| `src/spi/` | 1,100 | 5.6 秒（94 件） |
| `mods/draft-preview/hooks/` | 501（`timing.ts` を除く） | 0.9 秒（87 件） |

## 結論

- Python は mutmut がそのまま使える見込み。
- mod は、StrykerJS の切り替えの仕組みが使えないと考えられる。変異体を 1 つずつ複製に入れて `claude plugin test` を実行する、小さなスクリプトが必要になる。
- 点数の目標は置かず、変更した行の生き残りを 1 件ずつ判定する運用が、規模に合う。

## 限界

- mutmut と StrykerJS は、このリポジトリで実行していない。StrykerJS が mod で使えないことは、仕組みと上の実測からの推定。
- 他の道具（Stryker 以外の TypeScript の道具など）は比較していない。

## 試行：設計 10 の変更行（同日）

### 条件

- 対象は `timing.ts` と `register.tsx` の、設計 10 で変更した行。テストは 87 件（開始時）。
- 機械的な変異は [`scripts/mutate_mod.mjs`](../../scripts/mutate_mod.mjs)。関係・論理・算術演算子の置き換え、否定の除去、文の削除。
- 手作業の一覧（[manual.json](07-mutation-testing/manual.json)、43 件）は、機械的な変異を実行する前に作ってコミットした。
- 手作業の一覧から、後で削除した確認（`command`）の 1 件は除いてある。

### 結果

| | 件数 | 生き残り | うちテストの不足 |
| --- | --- | --- | --- |
| 手作業 | 43 | 7 | 5 |
| 機械的（全候補） | 83 | 5 | 2 |
| 機械的（1 行 1 個） | 42 | 4 | 2 |

- テストの不足で、両方に出たものはなかった。
- 機械的な変異だけで出た 2 件は、どちらも境界値（`<` と `<=`、`>=` と `>`）。1 件は設計 08 の行で、当時の手作業では見つかっていなかった。
- 手作業だけで出たものは、定数の変更、条件の一部の削除、`.catch` の削除。今回の道具では作れない。
- 全候補の実行は約 3 分。1 行 1 個でも、テストの不足は同じ 2 件が出た。
- 生き残りの内訳と対応は[テスト項目 10](../tests/10-input-timing.md#壊して確認)。

### 結論

機械的な変異は、手作業の代わりにはならないが、手作業の漏れを拾った。続けるなら、機械的な変異を 1 行 1 個で実行し、手作業は定数、条件、失敗の扱い、順序に絞る。

### 限界

- 1 回の試行。手作業の一覧と機械的な変異の規則は、同じ作成者（Claude）が作った。
- 手作業の一覧を作る時点で、機械的な変異の種類は分かっていた。
- テストが通らない原因は区別していない（実行時エラーと時間切れも「検出」に数える）。
