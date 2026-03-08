# delta.md

## Title
ContractCatalog Grounding for Classify and Feasibility

## Why

現行の Classify-Clarify ループは、LLM-backed・fail-closed・violation-based uncertainty という中核は満たしているが、次の弱点が残っている。

1. `candidate_operations` 抽出に暫定的なヒント層が残っており、runtime 側の語句ヒントに依存する比率が高い
2. FeasibilityCheck の contract grounding が弱く、`contract_excerpt` または等価な contract/catalog context が不足しても動作しうる経路がある
3. その結果、自然文 → candidate operation → feasibility → clarify / proceed の連鎖が、Contract Pack に十分 grounded されない場合がある

本deltaの目的は、Classify と Feasibility を **ContractCatalog / contract grounding 主体**に強化し、暫定ヒント層を補助へ後退させることである。

## What will change

今回の変更では、以下を導入または明示する。

1. runtime 起動時または初回参照時に `ContractCatalog` を構築する
2. `candidate_operations` は ContractCatalog 検索を主根拠として抽出する
3. LLM は candidate generation の補助または rerank に利用してよいが、catalog に存在しない操作を既知操作として確定してはならない
4. FeasibilityCheck は ContractCatalog の
   - operation id
   - aliases
   - required slots
   - blocked conditions
   - contract constraints
   を主根拠として判定する
5. contract grounding が不足する場合は `V_CONTRACT_GROUNDING_MISSING` を violation として記録し、Request(action) は fail-closed で停止する
6. 暫定ヒント層が使用された場合、その事実を evidence に記録する

## What must remain stable

以下は変更してはならない。

- Single Surface Input
- no-skip
- Policy Gate
- Evidence-first
- fail-closed
- Classify-Clarify is LLM-backed
- 特定ベンダ非依存の Contract / Spec
- デフォルト実装は OpenAI 互換
- `return_to` による resume semantics
- governed state / allowed transitions / gates / evidence を検証対象とする方針

## Non-targets

今回のdeltaでは、以下は対象外とする。

- 実アプリ固有の operation catalog 詳細設計
- ai-expense など外部アプリとの統合
- Policy Gate の本質変更
- Evidence schema の全面再設計
- 特定 LLM ベンダ固有機能への依存
- product-specific UI/UX の拡張

## Acceptance Criteria

- AC-CG-01 ContractCatalog が利用可能な場合、`candidate_operations` は catalog grounding を根拠に生成される
- AC-CG-02 `contract_excerpt` または等価な contract/catalog grounding が不足する場合、`V_CONTRACT_GROUNDING_MISSING` が記録され、Request(action) は fail-closed で停止する
- AC-CG-03 FeasibilityCheck は required slots / blocked conditions / contract constraints を catalog から参照して `missing_fields` を算出する
- AC-CG-04 Clarify 後の `missing_fields` 再計算は catalog / contract grounding に基づく
- AC-CG-05 暫定ヒント層が使われた場合、その事実が evidence に記録される
- AC-CG-06 live / stub / UI テストで、grounding 不足時に proceed しないことが確認できる

## Migration / rollout notes

- 既存のヒント層は即時削除ではなく、暫定 fallback として残してよい
- ただし fallback は ContractCatalog より優先してはならない
- fallback 使用時は evidence に `fallback_hint_used=true` または等価な記録を残すこと
- 実アプリ接続時は、app-specific catalog を ContractCatalog に接続して拡張する