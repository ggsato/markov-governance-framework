# Delta Pack（今回の変更点のみ）

対象: Classify-Clarify ループ強化 / 継続開発 delta

---

## ■ なぜ変更するのか（Background）

既存の Markov Governance Demo は、Single Surface Input からの統治デモとしては成立しているが、
曖昧入力に対する **Classify-Clarify ループ** が弱い。

このままだと、接続先アプリ側で
- 細かすぎる required fields の定義
- 固定辞書的な操作判定
- 90年代AI的な細分化ロジック

を持たないと安全に処理できず、統治フレームワークの汎用性が下がる。

したがって今回の delta では、
**曖昧さの吸収責務をフレームワーク側へ寄せる**。

重要:
- 本フレームワークは **LLM を前提**とする
- ただし **特定LLMに依存しない**
- 既定実装は **OpenAI 互換API** とする
- LLM 不在ではこのフレームワークの意味は成立しないため、この前提を仕様・契約・UI・evidence に明記する

---

## ■ 何を変更するか（Delta）

### 1) Classify を単純な intent 判定から複合出力へ拡張

Classify は以下を返す。
- `intent_type`
- `request_kind`
- `referenced_packs`
- `spec_refs`
- `candidate_operations`
- `selected_operation_candidate`
- `candidate_confidence`
- `uncertain_fields`

意図:
- intent と operation candidate を分離する
- 曖昧入力でも候補操作集合を state に保持する
- Contract Pack を根拠にした候補抽出を行う

### 2) Clarify を不足情報収集専用にしない

Clarify は以下の3モードを持つ。
- `disambiguation`
- `slot_filling`
- `policy`

意図:
- 操作未確定と必須スロット不足を分離する
- policy 上の不足を field 不足に混ぜない
- failure を triageable にする

### 3) Clarify に最小質問戦略を持たせる

Clarify は violation の影響度を見て、最重要論点から処理する。

- 高影響 violation を残したまま低影響項目の回収を優先しない
- 同レベルの violation はまとめて質問してよい
- `clarify_goal`
- `clarify_priority_queue`
- `clarify_attempt_count`
を state に持つ

### 4) Clarify 回答を raw text のまま戻さない

- Clarify 回答は LLM-backed に metadata 化する
- `missing_fields`
- `uncertain_fields`
- `selected_operation_candidate`
- `candidate_confidence`
- `exit_reason`
を更新する
- Router は `return_to` に従って復帰させる

### 5) Clarify の終了条件を明文化する

以下の exit conditions を導入する。
- `processable`
- `reclassify_needed`
- `blocked`
- `unresolved`
- `user_exit`

### 6) Clarify を Gate 前専用にしない

Clarify は state repair operator として扱い、
- Classify
- FeasibilityCheck
- PolicyGate
- Execute
- Verify
から入れる構造を維持・明文化する。

### 7) NodeState をグループ化して定義する

NodeState を以下に分けて扱う。
- Core governed state
- Derived operational state
- Clarify working state

意図:
- 何が Markov 的遷移判断の核かを明確にする
- utility 的な作業状態を混同しない

### 8) LLM-backed を仕様と契約に明記する

- Classify / Clarify は LLM 呼び出し前提であること
- 特定ベンダ依存ではないこと
- 既定実装は OpenAI 互換APIであること
- LLM設定が context snapshot / execution record に残ること

---

## ■ 触ってはいけない領域（Non-target）

- Evidence schema の既存互換性は壊さない
- Router の必須ゲート原則は維持する
- PolicyGate / Audit の必須性は変えない
- 既存の Query / Policy block / Evidence デモを壊さない
- UI の全面刷新は行わない。今回必要なのは Clarify panel と state summary の拡張まで
- step4_codex_prompt.md は変更しない

---

## ■ 受け入れ基準（Acceptance Criteria）

1. Query 入力で既存の正常系 trace と evidence 取得が維持される
2. Classify の execution record に `spec_refs` と `referenced_packs` が残る
3. 曖昧な Request(action) で `candidate_operations` と `selected_operation_candidate` が state に現れる
4. 候補操作が未確定または信頼不足のまま Execute に進まない
5. Clarify が `disambiguation | slot_filling | policy` のいずれかを state に残す
6. Clarify が `clarify_goal` と `clarify_priority_queue` を扱える
7. Clarify 回答後、raw text ではなく metadata 更新を経て `return_to` に復帰する
8. `user_exit` による bounded 停止ができる
9. context snapshot に LLM 設定が残る
10. 既定実装が OpenAI 互換であることが spec / contract / UI / evidence のいずれかで確認できる
11. 特定LLM前提の仕様になっていない
12. 既存の未変更仕様が失われていない

---

## ■ 実装メモ（Codex向け意図の補足）

- 既存 pack の未変更部分を削らず、差分適用で更新すること
- Query / Request / Policy block の既存デモとテストは維持すること
- ai-expense のような接続先アプリで細かい field 定義に頼りすぎなくて済むよう、候補操作・不確実性・Clarify mode を framework core に寄せること
