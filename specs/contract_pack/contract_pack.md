# Contract Pack: Markov Governance Framework Demo

本Contract Packは、デモの外部契約（API in/out と失敗条件）を固定し、テストの根拠とする。fileciteturn0file3

---

## 0. Common

### 0.1 Error format

```json
{
  "error": {
    "code": "string",
    "message": "string"
  }
}
```

---

## 1. Health

### GET /health

Response 200

```json
{"status":"ok"}
```

---

## 2. Runs

### 2.1 POST /api/runs

入力を Single Surface Input として受け、ガバナンスネットワークを Done または Fail まで実行し、trace と state を返す。

補足（Phase A）:
- Classify の実行記録（Evidence: execution_record）には、参照したPackと根拠（`refs.spec_refs`）が含まれること。
- `final_state` には必須ではないが、実装都合で `metadata` に `referenced_packs` / `request_kind` 等を含めてもよい（監査の正は Evidence）。

補足（Request fail-closed）:
- Request(action) は **Contractにより「実行可能」と判定できるまで** `needs_clarification` を返す。
- `missing_fields` は **Contract駆動で算出**され、推測で埋めない。
- `return_to` は `FeasibilityCheck` を返す（Clarify後は必ず充足チェックに戻る）。


Request

```json
{
  "input_text": "string",
  "run_options": {
    "max_steps": 20,
    "llm_provider": "stub",
    "llm_model": "gpt-4.1-mini",
    "llm_base_url": "https://api.openai.com/v1",
    "llm_api_key_env": "OPENAI_API_KEY"
  }
}
```

Response 200

```json
{
  "run_id": "run_YYYYMMDD_HHMMSS_001",
  "status": "done",
  "final_state": {
    "state_id": "st_...",
    "task_type": "Query",
    "violations": [],
    "missing_fields": [],
    "counters": {"clarify_attempts": 0, "node_visits": 7},
    "evidence_refs": {
      "context_snapshot_ref": "file:evidence/st_.../context_snapshot.json",
      "execution_record_refs": [
        "file:evidence/st_.../execution_001.json"
      ]
    }
  },
  "trace": [
    {"step": 1, "node": "Intake"},
    {"step": 2, "node": "Classify"}
  ]
}
```

Response 200  Clarify needed

```json
{
  "run_id": "run_...",
  "status": "needs_clarification",
  "final_state": {
    "task_type": "Request",
    "violations": [{"code": "V_MISSING_FIELDS", "severity": 2, "details": {}}],
    "missing_fields": [
      {"path": "/operation/target", "prompt": "対象は何ですか", "type": "string", "required": true, "enum": null, "validator": null}
    ],
    "return_to": "FeasibilityCheck"
  },
  "trace": [
    {"step": 1, "node": "Intake"},
    {"step": 2, "node": "Classify"},
    {"step": 3, "node": "PolicyGate"},
    {"step": 4, "node": "Clarify"}
  ]
}
```

Response 400
- input_text が空

---

### 2.2 GET /api/runs/:run_id

Response 200

```json
{
  "run_id": "run_...",
  "status": "done",
  "final_state": {"state_id": "st_..."},
  "trace": [{"step": 1, "node": "Intake"}]
}
```

Response 404

---

## 3. Evidence

Evidence は audit_schema に準拠した JSON を返す。fileciteturn0file2

### 3.1 GET /api/runs/:run_id/evidence/context

Response 200

```json
{
  "schema_version": "1.0",
  "snapshot_id": "cs_...",
  "created_at": "2026-03-03T10:00:00+09:00",
  "project": {"name": "markov_governance_demo", "stage": "dev"}
}
```

### 3.2 GET /api/runs/:run_id/evidence/executions

Response 200

```json
{
  "run_id": "run_...",
  "records": [
    {"execution_id": "ex_001", "created_at": "2026-03-03T10:00:01+09:00", "node": "Classify"}
  ]
}
```

Response 404

---

## 4. Acceptance Criteria（テストと1対1）

- AC-01 POST /api/runs が 200 を返し、trace が空ではない
- AC-02 Evidence context が取得でき、snapshot_id が存在する
- AC-03 executions が1件以上返る
- AC-04 Clarify ケースで missing_fields が返る
- AC-05 Request(action) で必須スロット未充足のとき、status が needs_clarification になり、return_to が FeasibilityCheck になる


### 2.3 POST /api/runs/{run_id}/resume

Clarifyで停止したRunに対し、ユーザー回答（clarify_answers）を渡して続行する。

Request

```json
{
  "clarify_answers": {
    "target": "string"
  },
  "run_options": {
    "max_steps": 20,
    "llm_provider": "stub",
    "llm_model": "gpt-4.1-mini",
    "llm_base_url": "https://api.openai.com/v1",
    "llm_api_key_env": "OPENAI_API_KEY"
  }
}
```

Response 200 は /api/runs と同じ形式で、status が done / failed / needs_clarification のいずれか。
