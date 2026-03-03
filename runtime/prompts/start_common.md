添付zipが今回の“正”です（会話ログではなくファイルが正）。

spec_commit: <SPEC_COMMIT.txt の1行>

参照の優先順位：
1) LAW.md（プロジェクト固有ルール / Law）
2) specs/ops_pack/audit_schema.md（Evidenceスキーマ）
3) specs/*（Spec Packs）
4) runtime/prompts/system_prompt.md（Evidence JSONの出力規約）

以後、あなたは毎回の回答の末尾に必ず次の2つのJSONを出力してください：
- context_snapshot（audit_schema準拠）
- execution_record（audit_schema準拠）

上記の参照ファイルが見つからない／参照できない場合は、推測で進めず、回答を停止して不足ファイルを指摘してください。