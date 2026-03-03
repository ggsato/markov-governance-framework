# Audit Schema（監査・再現スキーマ）

本スキーマは operator=AI の検収を「会話」ではなく「証跡」で可能にするための定義である。

- **Context Snapshot**：実行時に参照した「統治コンテキスト」を固定する（再現性の核）
- **Execution Record**：入力→分類→ゲート→判断→（必要なら）実行→出力を記録する（監査の核）

> このスキーマは **特定アプリの仕様パック内容そのもの** は要求しない。  
> ただし、`spec_refs / contract_refs / runbook_refs` は「参照した根拠」を指すため、実運用では該当パックが存在することが望ましい。

---

## Versioning

- schema_version: `"1.0"` から開始
- 互換性のため、**旧フィールド名（alias）** を許容してよい（ただし保存時は canonical に正規化すること）

---

## 0. Canonical fields（命名の正規化）

### 0.1 共通
- `schema_version`
- `created_at`（ISO8601、タイムゾーン込み推奨）
  - alias: `timestamp`

### 0.2 Context Snapshot
- `snapshot_id`
  - alias: `context_snapshot_id`

### 0.3 Execution Record
- `execution_id`
  - alias: `record_id`
- `context_snapshot_id`（= `snapshot_id` を参照）

---

## 1. Context Snapshot（実行時コンテクスト）

最低限、以下を毎回保存する（**必須**）：

- `snapshot_id`：一意ID
- `created_at`：作成時刻（UTC推奨）
- `project.stage`：`dev | staging | prod`
- `ai.model`：利用モデル識別子（変更検知のため）
- `governance.law.law_ref`：LAW参照
- `governance.packs.*.path`：参照パックのパス
- `governance.packs.*.fingerprint`：参照パックの指紋（sha256等）
- `governance.spec_commit`：`specs/` の git commit hash（なければ `"unknown"` で可）
- `governance.delta_fingerprint`：有効な `delta.md` の fingerprint（無ければ `"none"`）
- `governance.policy_fingerprint`：`policy.md` の fingerprint
- `environment.runtime`：`chatgpt_ui | api | batch | other`

> fingerprint は **最初は手動** でもよい（後で自動化する）。  
> git hash と fingerprint は役割が異なるため **両方持つ** のが望ましい。

### サンプル context_snapshot.json

```json
{
  "schema_version": "1.0",
  "snapshot_id": "cs_YYYYMMDD_HHMMSS_001",
  "created_at": "2026-02-26T12:34:56+09:00",

  "project": {
    "name": "expense_demo",
    "stage": "dev"
  },

  "ai": {
    "model": "gpt-5.2-thinking",
    "temperature": null
  },

  "governance": {
    "law": {
      "law": "LAW.md",
      "law_fingerprint": "sha256:..."
    },

    "spec_commit": "unknown",
    "delta_fingerprint": "none",
    "policy_fingerprint": "sha256:...",

    "packs": {
      "diagram_pack":  { "path": "specs/diagram_pack/diagram_pack.md",   "fingerprint": "sha256:..." },
      "contract_pack": { "path": "specs/contract_pack/contract_pack.md", "fingerprint": "sha256:..." },
      "spec_pack":     { "path": "specs/spec_pack/spec_pack.md",         "fingerprint": "sha256:..." },
      "ops_pack":      { "path": "specs/ops_pack/ops_pack.md",           "fingerprint": "sha256:..." },
      "delta_pack":    { "path": "specs/delta_pack/delta.md",            "fingerprint": "sha256:..." }
    },

    "policy": {
      "policy_ref": "specs/ops_pack/policy.md",
      "policy_fingerprint": "sha256:..."
    }
  },

  "environment": {
    "app_base_url": null,
    "runtime": "chatgpt_ui",
    "toolchain": ["chatgpt_ui"]
  }
}
```

---

## 2. Execution Record（実行記録）

### 2.1 共通フィールド（必須）

- `execution_id`：一意ID
- `created_at`：記録時刻
- `context_snapshot_id`：紐付け（snapshot_id）
- `input.raw_text`：入力本文
- `classification.intent_type`：`Command | Query | Incident | Request`
- `plan`：短い手順（1〜5行、**必須**）
- `refs`：
  - `spec_refs`：参照したSpecの箇所（パス＋見出し or 参照ID）
  - `contract_refs`：参照したContractの箇所
  - `runbook_refs`：参照したRunbookの箇所
  - `ops_refs`：Ops参照（任意。runbook以外のpolicy/known_issues等）
- `gate`：
  - `status`：`pass | warn | fail`
  - `checks[]`：チェック結果（後述の最小セットに準拠）
- `result.user_output`：ユーザーに返した最終出力

### 2.2 actions（Commandのみ必須）

- `actions[]`（Commandの場合は **空配列禁止**）：
  - `action_type`：`api_call | db_read | db_write | other`
  - `target`：endpoint / resource
  - `request_summary`：要約（機密はマスク）
  - `response_summary`：要約
  - `status`：`success | failed`
  - `error`：エラー概要（あれば）

### 2.3 approval（Commandのうち書き込み系で必須）

- `approval.required`：`none | confirm | two_step`
- `approval.state`：`requested | granted | denied`
- `approval.evidence`：誰が/いつ/何を承認したか（最小）

### 2.4 triage（Incident / Request で推奨、開発時は常に付けてよい）

- `triage.decision`：`in_spec_fix | delta | drop`
- `triage.finding_id`：`F-0001` のようなID
- `triage.reason`：短い理由

### サンプル execution_record.json

```json
{
  "schema_version": "1.0",
  "execution_id": "er_YYYYMMDD_HHMMSS_001",
  "created_at": "2026-02-26T12:34:56+09:00",
  "context_snapshot_id": "cs_YYYYMMDD_HHMMSS_001",

  "input": {
    "raw_text": "明細が更新できない",
    "channel": "chatgpt_ui"
  },

  "classification": {
    "intent_type": "Incident",
    "confidence": 0.7,
    "reason": "更新できない＝機能不全の可能性。まずSpecに該当機能があるか確認が必要。"
  },

  "plan": [
    "Specで『更新導線』の有無を確認",
    "Contractで更新APIのin/outと失敗条件を確認",
    "再現条件（対象ID、操作手順、エラー表示）を収集",
    "decision（in_spec_fix/delta/drop）を確定"
  ],

  "refs": {
    "spec_refs": [],
    "contract_refs": [],
    "runbook_refs": [],
    "ops_refs": [],
    "notes": "参照した箇所があればパス＋見出しで記録"
  },

  "gate": {
    "status": "warn",
    "checks": [
      { "id": "vC_unknowns_resolved", "result": "pass", "evidence": "unknowns: []" },
      { "id": "vK_refs_attached", "result": "warn", "evidence": "spec/contract refs are empty" },
      { "id": "vO_ops_refs_attached", "result": "warn", "evidence": "runbook/policy refs are empty" }
    ]
  },

  "triage": {
    "decision": "in_spec_fix",
    "reason": "Spec上の更新導線がある前提なら不具合。なければRequest/deltaへ分岐。",
    "finding_id": "F-0007"
  },

  "approval": {
    "required": "none",
    "state": "requested",
    "evidence": null
  },

  "actions": [],

  "result": {
    "user_output": "まず仕様上『更新』が存在するか確認します。更新導線（画面/AI I/F）と更新APIがSpec/Contractにあるかを示してください。あれば再現手順を一緒に整理します。",
    "next_actions": [
      "更新しようとした明細ID（または条件）を教えてください",
      "操作した導線（画面/AI I/F）とエラー表示の有無を教えてください"
    ]
  }
}
```

---

## 3. Gate（最小セット：vC / vK / vO）

最初は点数化せず、`pass|warn|fail` でよい。

- `vC_unknowns_resolved`：unknowns を残していない（または notes に逃がした）
- `vK_refs_attached`：`in_spec_fix/delta` を名乗るなら `spec_refs` or `contract_refs` が最低1つはある
- `vO_ops_refs_attached`：運用判断（承認要否・禁止事項・証跡要件）をするなら `runbook_refs` or `ops_refs` が最低1つはある

---

## 4. 保存運用（Step 1 / UI運用）

- UI上でも、各回答に **Context Snapshot** と **Execution Record** を必ず添付する
- 保存時に alias を canonical に正規化してよい
- 最初は手動コピペで `evidence/` に保存してOK（のちにAPI化で自動化）

