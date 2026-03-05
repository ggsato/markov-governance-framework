# Delta Pack（今回の差分）

対象: 2026-03-05 / Triage Findings: F-0001（Phase A）, F-0003（Request fail-closed）

---

## ■ なぜ変更したのか（Background）

### F-0001（Phase A）
Single Surface Input の出力が「specs を根拠にした回答」にならず、LLM のドメイン推測に引っ張られて一貫性が落ちる。
その結果、デモとして

- どの Spec Pack を参照したのか
- どの箇所を根拠にしたのか
- 操作要求なら Contract（該当API）を確認したのか / 不足情報を Clarify で回収したのか

が追えない。

### F-0003（critical）
Request（特に「実行して」等の曖昧入力）で、Contract/Spec による実行可能性判定を経ずに Execute 相当の断定をしてしまい、
missing_fields → Clarify → 充足 → 実行 という統治ループ（fail-closed）が崩れる。

---

## ■ 何を変更するか（Delta）

### 1) Spec-driven assistant（Phase A）: Spec ルーティング + 内部Spec照会

Classify 後に以下を追加する（新ノード追加ではなく **既存Classifyの責務拡張**でよい）。

- intent_type を固定セットで確定：`Query | Request | Incident | Command`
- Request の場合は `request_kind: action | info` を必ず確定（既存の `LLMClient.classify_intent_details` を利用）
- **specルーティング**：intent（+ request_kind）から参照Pack集合（referenced_packs）を決定（規則は spec_pack.md に明文化）
- **内部Spec照会**：referenced_packs の範囲で「見出しチャンク検索」を行い、根拠ポインタ `spec_refs` を生成

### 2) Request fail-closed: 実行可能性判定ノード（FeasibilityCheck）を追加

Request(action) は「実行可能と証明できるまで Clarify」を不変条件とする。

- **責務分離**：Classify は意図推定のみ。実行可能性判定（必須スロット算出と充足チェック）は FeasibilityCheck が担当。
- Request(action) で必須スロット未充足なら、常に `missing_fields` を返し `status=needs_clarification` で停止（推測で埋めない）。
- Clarify 後は `return_to=FeasibilityCheck` で必ず充足チェックに戻す（未充足なら再Clarify、充足時のみ PolicyGate → Execute）。
- 「実在しない操作」を断定しない（Contract に該当 operation が無い／未確定なら fail-closed で Clarify または Fail）。

#### 2.1 LLMによるContract照合（実装詳細）

- 実行可能性判定は、固定ロジックではなく LLM で Contract Pack を照合して行う。
- Request(action) では以下の順で判定する：
  1. `operation/name` または `operation/target` が与えられている場合、LLMで Contract照合し、実行可否を判定
  2. 与えられていない場合、LLMで `operation_candidate`（候補操作）を推定
  3. 候補の信頼度が閾値（MVP実装: `confidence >= 0.8`）以上なら、`/operation/confirm` で yes/no 確認を要求
  4. `yes` のみ通過（`validated_operation` を確定）、`no` または不明は Clarify 継続
- fail-closed 原則：
  - LLMが不確実な場合は実行に進めない（`needs_clarification`）
  - Contractに無い操作は `missing_fields` を返して再入力を求める

### 3) Evidence（根拠の保持）

- UIの結果表示は肥大化させない（根拠確認は Evidence JSON で行う）
- execution_record に以下を残す（監査の正）
  - `refs.spec_refs`（Pack path + section anchor）
  - `refs.referenced_packs`（参照Pack集合。スキーマ外の拡張フィールドとして追加可）

（注）Phase B（起動時コンパイル/索引常備）は本deltaでは非対象。

---

## ■ 触ってはいけない領域（Non-target）

- Evidence スキーマの互換性は壊さない（拡張は可だが既存フィールドを削除/改名しない）
- Router の「必須ゲート（PolicyGate/Audit）をスキップしない」原則は維持
- UI/UX の大規模改修はしない（Evidenceリンクで確認できればよい）

---

## ■ 受け入れ基準（Acceptance Criteria）

### Phase A
1. Classify の execution_record に `refs.spec_refs` が含まれる
   - 形式: `specs/<pack>/...md#<section-anchor>` または同等に一意に特定できる表現
2. Classify の execution_record に `refs.referenced_packs` が含まれる（拡張で可）
3. spec_pack.md に specルーティング規則が明文化され、実装がそれに準拠している
4. UIは「Evidenceリンク」から上記フィールドを確認できる（結果本文に長文を埋め込まない）
5. 自動テストで最低1件、Query入力に対して spec_refs が生成されることを検証する

### Request fail-closed
6. Request(action) で必須スロットが未充足のとき、`status=needs_clarification` を返し、`return_to=FeasibilityCheck` になる
7. Request(action) で必須スロット充足後のみ PolicyGate → Execute に進む（未充足のまま Execute へ進まない）
8. 自動テストで最低1件、曖昧な Request(action) → missing_fields → resume → done の状態遷移が成立する
