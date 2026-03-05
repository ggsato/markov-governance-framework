# Triage Report

> Step 4.1 output. All findings must be finalized to proceed.

- total: 3 / in_spec_fix: 0 / delta: 2 / drop: 1

## 1. In-spec fix

- (none)

## 2. Delta

- **F-0001** (major)
  - expected: Single Surface Input への入力に対して、意図（操作要求/使い方質問/機能要望/障害等）に応じて参照すべき Spec Pack を絞り込み、 (1) 操作要求ではユーザー・アクション・対応エンドポイント（Contract）を確認し、不足情報を Clarify で回収する。 (2) 使い方質問や機能要望では diagram_pack/spec_pack 等を参照して回答する。
  - actual: 現行は LLM がドメイン推測に引っ張られやすく、specs に基づく参照回答（どのPackを根拠にしたか／該当endpointは何か／不足は何か）が一貫して出ない。 「specルーティング」と「spec照会（内部処理）」の分離が未実装。
  - spec_refs:
    - specs/spec_pack/spec_pack.md#4.2 Spec routing table
    - specs/spec_pack/spec_pack.md#4.3 Spec lookup（見出しチャンク検索）

- **F-0003** (critical)
  - expected: Request は「Contractに基づき実行可能だと証明できるまで Clarify」に留まり、未充足の必須スロットは missing_fields として返す（fail-closed）。 充足時のみ Execute に進み、refs（contract/spec）を監査線として強く残す。
  - actual: 「実行して」等の曖昧入力に対し、Clarifyで仕様パックと無関係なドメイン文言（例: 経費精算で明細を追加したい）を与えると、 Contract/Specで実行可能性を検証せずに Execute 相当の回答生成に進み、 「明細追加の操作を実行します。対象が未確定ならClarifyで…」のように実在しない/未確定な操作を断定してしまう。 これにより missing_fields→Clarify→充足→実行 の統治ループが崩れ、evidence.refs が監査線として弱くなる。
  - spec_refs:
    - specs/spec_pack/spec_pack.md#4.x（Requestの不変条件・状態遷移） ※今回のdeltaで追記が必要
  - contract_refs:
    - specs/contract_pack/contract_pack.md#2 Run API（missing_fieldsの意味） ※今回のdeltaで追記が必要

## 3. Drop

- **F-0002** (minor)
  - expected: specs が大規模化しても、共通前提（用語、Pack責務、主要API一覧、Clarifyの不足情報テンプレ等）を起動時にコンパイルして常備し、 追加で必要な箇所のみを spec照会で抜粋して LLM に渡す（コンパイル＝索引/規約、事実＝原典抜粋で裏取り）。
  - actual: 現行はコンパイル層がなく、都度のspec参照・抜粋方式が未整備。spec肥大化時の会話効率と一貫性の確保が未実装。
  - spec_refs:
    - specs/spec_pack/spec_pack.md#4.5 Non-target（Phase B）
  - drop_reason: Phase B（起動時コンパイル）は今回のMVPスコープ外として明記済み。次deltaで再検討するため今回は見送り（記録のみ）。
