# Findings (Triage Input)

このファイルは LAW.md Step 4.1 Triage の入力（動作確認メモ→Finding化）です。

更新日時: 2026-03-05 12:00

---

## F-0001: Spec-driven assistant（Phase A）— Intent別 spec ルーティング + 内部Spec照会の導入

```yaml
id: F-0001
area: workflow
screen: "Single Surface Input"
role: "operator=Human (demo UI) / operator=AI (runtime)"
severity: major
status: untriaged
expected: >
  Single Surface Input への入力に対して、意図（操作要求/使い方質問/機能要望/障害等）に応じて参照すべき Spec Pack を絞り込み、
  (1) 操作要求ではユーザー・アクション・対応エンドポイント（Contract）を確認し、不足情報を Clarify で回収する。
  (2) 使い方質問や機能要望では diagram_pack/spec_pack 等を参照して回答する。
actual: >
  現行は LLM がドメイン推測に引っ張られやすく、specs に基づく参照回答（どのPackを根拠にしたか／該当endpointは何か／不足は何か）が一貫して出ない。
  「specルーティング」と「spec照会（内部処理）」の分離が未実装。
repro_steps:
  - "Single Surface Input に操作要求や質問（例: 『経費精算の明細を追加して』）を入力して実行"
  - "結果が specs の根拠（参照したPack/該当箇所）と、必要なContract/API確認、不足情報の収集につながらないことを確認"
evidence:
  - "ユーザー会話ログ（本スレ）: Phase A/B の要望整理と現行挙動の齟齬"
unknowns: []
spec_refs:
  - "specs/spec_pack/spec_pack.md#4.2 Spec routing table"
  - "specs/spec_pack/spec_pack.md#4.3 Spec lookup（見出しチャンク検索）"
contract_refs:
decision: delta
drop_reason: ""
notes: >
  要望は「specs を権威として回答する Single Surface Input」。フレームワーク固有の説明を埋め込むのはデモとして不正確になり得るため、
  specs参照を中心に設計する。Phase A は specルーティング＋内部Spec照会（必要部分の抜粋提示）により、specs肥大化時も効率化する。
  
  Step 2で以下を確定：intent_type固定（Query|Request|Incident|Command）、Requestは既存のrequest_kind(action|info)を継続、根拠提示はEvidenceで確認、specルーティング表はspec_packに明文化、内部Spec照会は見出しチャンク検索をMVPとする。

```

補足（自由記述）
- Phase A は仕様・挙動の拡張に該当するため、in_spec_fix ではなく delta で扱う前提（次ターンで Pack 更新→再実装）。

---

## F-0002: Spec-driven assistant（Phase B）— 起動時コンパイル（索引/規約） + 参照抜粋のハイブリッド

```yaml
id: F-0002
area: workflow
screen: "Single Surface Input"
role: "operator=Human / operator=AI"
severity: minor
status: untriaged
expected: >
  specs が大規模化しても、共通前提（用語、Pack責務、主要API一覧、Clarifyの不足情報テンプレ等）を起動時にコンパイルして常備し、
  追加で必要な箇所のみを spec照会で抜粋して LLM に渡す（コンパイル＝索引/規約、事実＝原典抜粋で裏取り）。
actual: >
  現行はコンパイル層がなく、都度のspec参照・抜粋方式が未整備。spec肥大化時の会話効率と一貫性の確保が未実装。
repro_steps:
  - "specs が増えることを想定し、複数の入力タイプ（操作/質問/要望）を Single Surface Input に投入"
  - "回答が毎回の参照抜粋に依存しすぎて前提が揺れる／もしくは不要な全文同梱でコスト増になるリスクを確認"
evidence:
  - "ユーザー会話ログ（本スレ）: Phase B（コンパイル常備）検討要望"
unknowns: []
spec_refs:
  - "specs/spec_pack/spec_pack.md#4.5 Non-target（Phase B）"
contract_refs:
decision: drop
drop_reason: "Phase B（起動時コンパイル）は今回のMVPスコープ外として明記済み。次deltaで再検討するため今回は見送り（記録のみ）。"
notes: >
  Phase B は Phase A の上に載る最適化レイヤ。LLMの圧縮は捨て情報が出るため、
  コンパイルを「索引/規約」に限定し、詳細仕様は原典抜粋を常に添える方針が望ましい。
  
  Phase B（起動時コンパイル）は今回のdeltaでは非対象としてdelta.mdに明記し、次ターン以降の検討とする。

```

補足（自由記述）
- Phase B は性能・運用の最適化であり、Phase A の設計が固まった後に delta として実装するのが安全。

---

## F-0003: Requestは「実行可能と証明できるまでClarify」（fail-closed）でなければならない

```yaml
id: F-0003
area: workflow
screen: "Single Surface Input"
role: "operator=AI (runtime) / operator=Human (demo UI)"
severity: critical
status: untriaged
expected: >
  Request は「Contractに基づき実行可能だと証明できるまで Clarify」に留まり、未充足の必須スロットは missing_fields として返す（fail-closed）。
  充足時のみ Execute に進み、refs（contract/spec）を監査線として強く残す。
actual: >
  「実行して」等の曖昧入力に対し、Clarifyで仕様パックと無関係なドメイン文言（例: 経費精算で明細を追加したい）を与えると、
  Contract/Specで実行可能性を検証せずに Execute 相当の回答生成に進み、
  「明細追加の操作を実行します。対象が未確定ならClarifyで…」のように実在しない/未確定な操作を断定してしまう。
  これにより missing_fields→Clarify→充足→実行 の統治ループが崩れ、evidence.refs が監査線として弱くなる。
repro_steps:
  - "Single Surface Input に『実行して』と入力して実行"
  - "Clarifyで仕様パックと無関係な文言『経費精算で明細を追加したい』を入力"
  - "Contract/Spec参照に基づく実行可能性判定を経ず、実行を断定する回答が生成されることを確認"
evidence:
  - "ユーザー報告（本スレ）: Clarify後の回答例"
unknowns: []
spec_refs:
  - "specs/spec_pack/spec_pack.md#4.x（Requestの不変条件・状態遷移） ※今回のdeltaで追記が必要"
contract_refs:
  - "specs/contract_pack/contract_pack.md#2 Run API（missing_fieldsの意味） ※今回のdeltaで追記が必要"
decision: delta
drop_reason: ""
notes: >
  必要な仕様変更（Codex提案）:
  1) Classify と 実行可能性判定 を責務分離（Classifyは意図推定のみ）。
  2) Request は「実行可能と証明できるまで Clarify」を不変条件にする（fail-closed）。
  3) 必須スロットは Contract 駆動で機械算出し、未充足なら常に missing_fields を返す。
  4) Clarify後は return_to で実行可能性判定へ戻し、未充足なら再Clarify、充足時のみ Execute。
  5) テストは文言依存ではなく状態遷移依存で保証（Request + required未充足 => needs_clarification）。
```

補足（自由記述）
- ドメイン文言へのヒューリスティック対応ではなく、構造として fail-closed を保証することが目的。

---
