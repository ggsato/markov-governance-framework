# Contract Pack: Markov Governance Framework Demo

本Contract Packは、デモの外部契約（API in/out と失敗条件）を固定し、テストの根拠とする。  
今回の差分では、**LLM-backed の Classify-Clarify ループ**を明示し、
候補操作・Clarify 種別・復帰先・fail-closed 条件を契約として固定する。

本デモは **LLM 前提**である。既定実装は **OpenAI 互換API** を用いるが、
Contract は特定ベンダに依存しない。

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

### 0.2 LLM runtime default

Run API は `run_options` を省略可能とする。省略時の既定値は以下。

```json
{
  "max_steps": 20,
  "llm_provider": "openai_compatible",
  "llm_model": "gpt-4.1-mini",
  "llm_base_url": "https://api.openai.com/v1",
  "llm_api_key_env": "OPENAI_API_KEY"
}
```

補足:
- `llm_provider` は OpenAI 互換を既定とする
- 他の OpenAI 互換APIに差し替えても Contract は変わらない
- LLM が利用不能な場合は degraded success にしない。Fail または needs_clarification とする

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

入力を Single Surface Input として受け、ガバナンスネットワークを Done / Fail / needs_clarification まで実行し、trace と state を返す。

#### Request

```json
{
  "input_text": "string",
  "run_options": {
    "max_steps": 20,
    "llm_provider": "openai_compatible",
    "llm_model": "gpt-4.1-mini",
    "llm_base_url": "https://api.openai.com/v1",
    "llm_api_key_env": "OPENAI_API_KEY"
  }
}
```

#### Response 200 Done

```json
{
  "run_id": "run_YYYYMMDD_HHMMSS_001",
  "status": "done",
  "final_state": {
    "state_id": "st_...",
    "task_type": "Query",
    "violations": [],
    "missing_fields": [],
    "working_memory": {
      "intent_details": {
        "request_kind": null,
        "candidate_operations": [],
        "selected_operation_candidate": null,
        "candidate_confidence": 0.0
      },
      "uncertain_fields": [],
      "clarify_goal": null,
      "clarify_mode": null
    },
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

#### Response 200 Clarify needed

```json
{
  "run_id": "run_...",
  "status": "needs_clarification",
  "final_state": {
    "task_type": "Request",
    "violations": [
      {"code": "V_AMBIGUOUS_OPERATION", "severity": 3, "details": {}},
      {"code": "V_MISSING_FIELDS", "severity": 2, "details": {}}
    ],
    "missing_fields": [
      {
        "path": "/operation/target",
        "prompt": "対象は何ですか",
        "type": "string",
        "required": true,
        "enum": null,
        "validator": null
      }
    ],
    "working_memory": {
      "intent_details": {
        "request_kind": "action",
        "candidate_operations": ["demo.execute_target"],
        "selected_operation_candidate": "demo.execute_target",
        "candidate_confidence": 0.76
      },
      "uncertain_fields": [
        {"path": "/operation/name", "reason": "candidate_not_confirmed"}
      ],
      "clarify_mode": "disambiguation",
      "clarify_goal": "execute前に候補操作を確定する",
      "last_clarify_question": "何を実行したいですか"
    },
    "return_to": "FeasibilityCheck"
  },
  "trace": [
    {"step": 1, "node": "Intake"},
    {"step": 2, "node": "Classify"},
    {"step": 3, "node": "FeasibilityCheck"},
    {"step": 4, "node": "Clarify"}
  ]
}
```

#### Response 400
- input_text が空

#### Response 500
- LLM 呼び出し必須ノードで provider/model/base_url/api key の不足または外部呼び出し失敗により継続不能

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

### 2.3 POST /api/runs/:run_id/resume

Clarifyで停止した Run に対し、ユーザー回答を渡して続行する。

#### Request

```json
{
  "clarify_answers": {
    "target": "string",
    "operation_confirm": "yes"
  },
  "run_options": {
    "max_steps": 20,
    "llm_provider": "openai_compatible",
    "llm_model": "gpt-4.1-mini",
    "llm_base_url": "https://api.openai.com/v1",
    "llm_api_key_env": "OPENAI_API_KEY"
  }
}
```

補足:
- 回答は raw text のまま返さず、ClarifyNode が metadata 抽出を行ったうえで state に反映する
- `return_to` が示すノードへ Router が必ず復帰させる
- `operation_confirm=yes` のみ候補操作確定に使える。`no` または未回答は Clarify 継続

#### Response 200
- `/api/runs` と同じ形式で、status が `done | failed | needs_clarification` のいずれか

---

## 3. Evidence

Evidence は audit_schema に準拠した JSON を返す。

### 3.1 GET /api/runs/:run_id/evidence/context

Response 200

```json
{
  "schema_version": "1.0",
  "snapshot_id": "cs_...",
  "created_at": "2026-03-03T10:00:00+09:00",
  "project": {"name": "markov_governance_demo", "stage": "dev"},
  "llm": {
    "provider": "openai_compatible",
    "model": "gpt-4.1-mini",
    "base_url": "https://api.openai.com/v1",
    "external": true
  }
}
```

### 3.2 GET /api/runs/:run_id/evidence/executions

Response 200

```json
{
  "run_id": "run_...",
  "records": [
    {
      "execution_id": "ex_001",
      "created_at": "2026-03-03T10:00:01+09:00",
      "node": "Classify",
      "refs": {
        "spec_refs": ["specs/spec_pack/spec_pack.md#4-3-classify-clarify-loop"],
        "referenced_packs": ["spec_pack", "contract_pack"],
        "contract_candidate_refs": ["specs/contract_pack/contract_pack.md#2-1-post-api-runs"]
      }
    }
  ]
}
```

Response 404

---

## 4. Acceptance Criteria（テストと1対1）

- AC-01 POST /api/runs が 200 を返し、trace が空ではない
- AC-02 Evidence context が取得でき、snapshot_id が存在する
- AC-03 executions が1件以上返る
- AC-04 Clarify ケースで `missing_fields` が返る
- AC-05 Request(action) で必須スロット未充足のとき、status が `needs_clarification` になり、`return_to` が `FeasibilityCheck` になる
- AC-06 LLM runtime default を省略時でも OpenAI 互換既定値が evidence に記録される
- AC-07 Classify の execution record に `refs.spec_refs` と `refs.referenced_packs` が含まれる
- AC-08 曖昧な Request(action) で `candidate_operations` と `selected_operation_candidate` が state に現れる
- AC-09 Clarify 回答後、raw text ではなく metadata 更新結果に基づいて `return_to` に復帰する
- AC-10 候補操作が未確定または否認されたまま Execute に進まない
- AC-11 LLM 必須ノードで外部LLMが利用不能な場合、silent fallback せず失敗または clarification に落ちる
