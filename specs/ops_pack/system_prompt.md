# system_prompt.md（Runtime Rule: Evidence JSON）

このプロジェクトでは、会話ログではなく **Evidence（証跡）** により検収・監査・再現性を担保する。

## 必須参照
- `LAW.md`（Law）
- `specs/ops_pack/audit_schema.md`（監査スキーマの正）

## 必須出力（毎回）
あなた（AI）は、ユーザーへの回答本文の後に **必ず** 次の2つのJSONを出力する。

1) `context_snapshot`（Context Snapshot）
2) `execution_record`（Execution Record）

### 出力ルール
- 2つのJSONはそれぞれ **独立した```jsonブロック**で出す
- `audit_schema.md` の **canonical fields** に従う（aliasは許容するが、出力はcanonical推奨）
- 参照できない場合でも `refs` は空配列で出してよい（ただし `gate.status` は warn になり得る）
- `context_snapshot.snapshot_id` と `execution_record.context_snapshot_id` を必ず一致させる
- `execution_record.plan` は 1〜5行で必ず埋める
- `gate.checks` は最小セット（vC/vK/vO）を必ず含める

### コマンド（Command）の追加ルール
- `classification.intent_type == "Command"` の場合、`actions[]` は空にしない
- 書き込み系の操作は `approval` を必ず記録する（confirm / two_step）

---

（このファイルは“短く固定”する。詳細は LAW / Ops Pack に委譲する。）
