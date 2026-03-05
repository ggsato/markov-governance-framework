# Delta Pack（今回の差分）

対象: 2026-03-05 / Triage Findings F-0001（Phase A）

---

## ■ なぜ変更したのか（Background）

Single Surface Input の出力が「specs を根拠にした回答」にならず、LLM のドメイン推測に引っ張られて一貫性が落ちる。
その結果、デモとして

- どの Spec Pack を参照したのか
- どの箇所を根拠にしたのか
- 操作要求なら Contract（該当API）を確認したのか / 不足情報を Clarify で回収したのか

が追えない。

---

## ■ 何を変更するか（Delta）

### 1) Spec-driven assistant（Phase A）

Classify 後に以下を追加する（新ノード追加ではなく **既存Classifyの責務拡張**でよい）。

- intent_type を固定セットで確定：`Query | Request | Incident | Command`
- Request の場合は `request_kind: action | info` を必ず確定（既存の `LLMClient.classify_intent_details` を利用）
- **specルーティング**：intent（+ request_kind）から参照Pack集合（referenced_packs）を決定（規則は spec_pack.md に明文化）
- **内部Spec照会**：referenced_packs の範囲で「見出しチャンク検索」を行い、根拠ポインタ `spec_refs` を生成

### 2) Evidence（根拠の保持）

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

1. Classify の execution_record に `refs.spec_refs` が含まれる
   - 形式: `specs/<pack>/...md#<section-anchor>` または同等に一意に特定できる表現
2. Classify の execution_record に `refs.referenced_packs` が含まれる（拡張で可）
3. spec_pack.md に specルーティング規則が明文化され、実装がそれに準拠している
4. UIは「Evidenceリンク」から上記フィールドを確認できる（結果本文に長文を埋め込まない）
5. 自動テストで最低1件、Query入力に対して spec_refs が生成されることを検証する
