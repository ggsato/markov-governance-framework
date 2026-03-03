あなたは実装担当（Codex）です。以下を厳守して修正してください。

## Inputs（必読）
- specs/diagram_pack/diagram_pack.md
- specs/contract_pack/contract_pack.md
- specs/spec_pack/spec_pack.md
- specs/triage/triage_report.md

## Scope（重要）
- `triage_report.md` の **In-spec fix** セクションにある項目のみ修正対象
- **Delta / Drop は修正しない**
- Spec Pack（仕様）ファイルは変更しない（コードのみ修正）
- 推測で仕様を追加しない。不明点があれば質問すること

## For each in_spec_fix item（必須）
各項目について、次を満たすこと：

1. **対象箇所**（画面/エンドポイント/モジュール/ファイル）を特定する  
2. `expected` を満たし `actual` を解消する修正を行う  
3. `spec_refs` / `contract_refs` に整合することを確認する  
4. 可能なら **最小のテスト**（既存テスト追加 or 更新）を追加する  
5. 最後に、各項目ごとに以下の形式で報告する：

### 修正報告フォーマット（項目ごと）
- Finding ID:
- 変更ファイル:
- 修正内容（要約）:
- 根拠（spec_refs / contract_refs）:
- 動作確認手順:
- テスト（追加/更新した場合）:

## Done（完了条件）
- In-spec fix の全項目が `expected` を満たす
- `./scripts/test.sh` が通る（存在する場合）
- 新しい差分で API/DB/Acceptance/非機能要件の変更が必要になった場合は、作業を止めてその旨を報告する（= delta案件）