# Step 1.7 — Contract Pack Draft for ClarifyRequest-Centered Runtime

## Purpose

This Contract Pack draft translates the confirmed Diagram Pack into a contract surface that is usable for both:

1. runtime API implementation, and
2. `ContractCatalog` ingestion inside the governance runtime.

The central design decision is:

- Clarify does not own domain interpretation.
- Upstream nodes emit a structured `clarify_request`.
- The UI and resume API must preserve answer paths.
- Contract metadata must support not only invocation but also disambiguation and blocker resolution.

This document defines the **governance runtime contract first**.
Domain-specific examples are moved to an appendix so that the main body remains suitable for the framework itself.

---

## 1. Contract Design Principles

### 1.1 Runtime contract principles

- The runtime must keep a small external surface.
- Runtime state must remain resumable from explicit state only.
- Clarify interactions must be path-preserving.
- Router must not require hidden UI-only or prompt-only state.
- Execution evidence must be inspectable without replaying conversation history.

### 1.2 ContractCatalog-oriented principles

The runtime needs a contract shape that supports two layers:

- **execution layer**: what operation can be invoked and with what input/output
- **resolution layer**: how nodes narrow candidate operations, explain missing information, and build blocker-driven `clarify_request`

Therefore the contract pack should include metadata that is usually omitted in a plain API contract.

Natural-language understanding is not delegated to the contract itself.
The intended runtime split is:

- LLM-first interpretation for natural-language input
- ContractCatalog / contract excerpt grounding before execution

In other words, ContractCatalog is the grounding source for candidate validation and blocker construction, not a requirement to perform rule-based natural-language parsing by itself.

### 1.3 Scope boundary for this Contract Pack

This pack is for the **governance runtime** itself, not for any single governed business application.
Therefore:

- the main contract examples must be framework-generic,
- operation examples must illustrate resolution and execution structure without assuming a specific business domain,
- domain customization examples may appear in an appendix.

---

## 2. Shared Schemas

### 2.1 GovernedStateSummary

```json
{
  "state_id": "st_23986a54ac08",
  "run_id": "run_23986a54ac08",
  "task_type": "Request",
  "status": "blocked",
  "return_to": "FeasibilityCheck",
  "current_node": "Clarify",
  "context_snapshot_id": "cs_20260309_001",
  "violation_codes": ["missing_required_slot"],
  "updated_at": "2026-03-09T16:48:40Z"
}
```

### 2.2 Violation

```json
{
  "code": "missing_required_slot",
  "message": "Required information is missing for the next allowed transition.",
  "severity": "error",
  "source_node": "FeasibilityCheck",
  "blocking": true
}
```

### 2.3 RequiredAnswer

```json
{
  "key": "request_kind",
  "path": "/intent/request_kind",
  "question": "Is this an execution request or an information request?",
  "reason": "Classify needs this to select the next allowed edge.",
  "expected_type": "string",
  "required": true,
  "enum_values": ["action", "info"]
}
```

### 2.4 ClarifyRequest

```json
{
  "source_node": "Classify",
  "return_to": "Classify",
  "mode": "classification",
  "goal": "Determine whether the request is action or info.",
  "blocking_reason": "classification_conflict",
  "current_hypothesis": {
    "intent_type": "Request",
    "request_kind": null,
    "candidate_operations": ["create_record", "submit_record"]
  },
  "required_answers": [
    {
      "key": "request_kind",
      "path": "/intent/request_kind",
      "question": "Is this an execution request or an information request?",
      "reason": "Classify needs this to select the next allowed edge.",
      "expected_type": "string",
      "required": true,
      "enum_values": ["action", "info"]
    }
  ],
  "candidate_answers": [
    {
      "label": "action",
      "confidence": 0.71,
      "why": ["action_like_phrase"]
    },
    {
      "label": "info",
      "confidence": 0.29,
      "why": ["explanatory_phrase"]
    }
  ],
  "success_condition": {
    "all_required_answers_present": true
  }
}
```

### 2.5 ClarifyResult

```json
{
  "answers_by_path": {
    "/intent/request_kind": "action",
    "/operation/intent": "submit_record"
  },
  "answer_metadata": {
    "/intent/request_kind": {
      "source": "user_form",
      "confirmed": true
    },
    "/operation/intent": {
      "source": "user_form",
      "confirmed": true
    }
  },
  "clarify_round": 1,
  "user_exit": false
}
```

### 2.6 OperationCandidate

```json
{
  "operation_name": "submit_record",
  "title": "Submit record",
  "confidence": 0.82,
  "why": ["submit_like_phrase", "matches_request_kind_action"]
}
```

### 2.7 ExecutionRecordSummary

```json
{
  "intent_type": "Request",
  "refs": {
    "diagram_pack": "diagram_pack.md",
    "contract_pack": "contract_pack.md",
    "ops_pack": []
  },
  "actions": [
    {
      "operation_name": "submit_record",
      "status": "executed"
    }
  ],
  "blocker": null,
  "resolved_paths": [
    "/intent/request_kind",
    "/operation/intent"
  ],
  "result": "success"
}
```

---

## 3. Runtime API Contracts

## 3.1 POST `/runs`

Create a governed run from a single surface input.

### Request

```json
{
  "input_text": "Please complete the relevant workflow for this item and submit it.",
  "attachments": [
    {
      "attachment_id": "att_001",
      "filename": "input_bundle.zip"
    }
  ],
  "operator_mode": "ai"
}
```

### Response — 201 Created (run created, immediately blocked)

```json
{
  "run": {
    "state_id": "st_23986a54ac08",
    "run_id": "run_23986a54ac08",
    "task_type": "Request",
    "status": "blocked",
    "return_to": "Classify",
    "current_node": "Clarify",
    "context_snapshot_id": "cs_20260309_001",
    "violation_codes": ["classification_conflict"],
    "updated_at": "2026-03-09T16:48:40Z"
  },
  "clarify_request": {
    "source_node": "Classify",
    "return_to": "Classify",
    "mode": "classification",
    "goal": "Determine whether the request is action or info.",
    "blocking_reason": "classification_conflict",
    "current_hypothesis": {
      "intent_type": "Request",
      "request_kind": null,
      "candidate_operations": ["create_record", "submit_record"]
    },
    "required_answers": [
      {
        "key": "request_kind",
        "path": "/intent/request_kind",
        "question": "Is this an execution request or an information request?",
        "reason": "Classify needs this to select the next allowed edge.",
        "expected_type": "string",
        "required": true,
        "enum_values": ["action", "info"]
      }
    ],
    "candidate_answers": [
      {"label": "action", "confidence": 0.88}
    ],
    "success_condition": {
      "all_required_answers_present": true
    }
  }
}
```

### Response — 201 Created (run progressed without blocker)

```json
{
  "run": {
    "state_id": "st_23986a54ac08",
    "run_id": "run_23986a54ac08",
    "task_type": "Query",
    "status": "completed",
    "return_to": null,
    "current_node": "Audit",
    "context_snapshot_id": "cs_20260309_001",
    "violation_codes": [],
    "updated_at": "2026-03-09T16:48:40Z"
  },
  "result": {
    "answer": "..."
  }
}
```

### Status codes

- `201 Created`: run accepted
- `400 Bad Request`: malformed request payload
- `422 Unprocessable Entity`: schema-valid but semantically unusable input
- `500 Internal Server Error`: unexpected runtime failure

### Error cases

- `input_text` missing
- unsupported attachment metadata
- operator mode unsupported
- runtime failed to create governed state

### Acceptance criteria

- A run is always created from one input surface.
- The response always includes a resumable run summary.
- If blocked, the response includes exactly one active `clarify_request`.
- No UI-only field names are introduced in the API.

---

## 3.2 GET `/runs/:run_id`

Fetch current run state summary.

### Response — 200 OK

```json
{
  "run": {
    "state_id": "st_23986a54ac08",
    "run_id": "run_23986a54ac08",
    "task_type": "Request",
    "status": "blocked",
    "return_to": "FeasibilityCheck",
    "current_node": "Clarify",
    "context_snapshot_id": "cs_20260309_001",
    "violation_codes": ["missing_required_slot"],
    "updated_at": "2026-03-09T16:50:12Z"
  },
  "active_clarify_request": {
    "source_node": "FeasibilityCheck",
    "return_to": "FeasibilityCheck",
    "mode": "slot_filling",
    "goal": "Collect the required execution slots for submit_record.",
    "blocking_reason": "missing_required_slot",
    "current_hypothesis": {
      "operation_name": "submit_record"
    },
    "required_answers": [
      {
        "key": "target_id",
        "path": "/operation/slots/target_id",
        "question": "What target object should be submitted?",
        "reason": "The operation requires a concrete target identifier.",
        "expected_type": "string",
        "required": true
      }
    ],
    "candidate_answers": [],
    "success_condition": {
      "all_required_answers_present": true
    }
  }
}
```

### Status codes

- `200 OK`
- `404 Not Found`

### Error cases

- unknown `run_id`
- run store unavailable

### Acceptance criteria

- Response reflects the current governed state, not stale UI cache.
- If blocked, `active_clarify_request` is path-preserving and resumable.
- If not blocked, `active_clarify_request` is absent or null.

---

## 3.3 POST `/runs/:run_id/resume`

Resume a blocked run with path-preserving answers.

### Request

```json
{
  "answers_by_path": {
    "/intent/request_kind": "action",
    "/operation/intent": "submit_record",
    "/operation/slots/target_id": "obj_001"
  },
  "answer_metadata": {
    "/intent/request_kind": {
      "source": "user_form",
      "confirmed": true
    },
    "/operation/intent": {
      "source": "user_form",
      "confirmed": true
    },
    "/operation/slots/target_id": {
      "source": "user_form",
      "confirmed": true
    }
  }
}
```

### Response — 200 OK (still blocked)

```json
{
  "run": {
    "state_id": "st_23986a54ac08",
    "run_id": "run_23986a54ac08",
    "task_type": "Request",
    "status": "blocked",
    "return_to": "FeasibilityCheck",
    "current_node": "Clarify",
    "context_snapshot_id": "cs_20260309_001",
    "violation_codes": ["missing_required_slot"],
    "updated_at": "2026-03-09T16:52:03Z"
  },
  "clarify_request": {
    "source_node": "FeasibilityCheck",
    "return_to": "FeasibilityCheck",
    "mode": "slot_filling",
    "goal": "Collect the remaining required slots for submit_record.",
    "blocking_reason": "missing_required_slot",
    "current_hypothesis": {
      "operation_name": "submit_record"
    },
    "required_answers": [
      {
        "key": "confirm_execute",
        "path": "/policy/confirm_execute",
        "question": "Do you want to proceed with execution after review?",
        "reason": "The policy gate requires explicit confirmation.",
        "expected_type": "boolean",
        "required": true
      }
    ],
    "candidate_answers": [],
    "success_condition": {
      "all_required_answers_present": true
    }
  }
}
```

### Response — 200 OK (resumed and finished)

```json
{
  "run": {
    "state_id": "st_23986a54ac08",
    "run_id": "run_23986a54ac08",
    "task_type": "Request",
    "status": "completed",
    "return_to": null,
    "current_node": "Audit",
    "context_snapshot_id": "cs_20260309_001",
    "violation_codes": [],
    "updated_at": "2026-03-09T16:53:11Z"
  },
  "result": {
    "operation_name": "submit_record",
    "status": "success"
  }
}
```

### Status codes

- `200 OK`
- `400 Bad Request`
- `404 Not Found`
- `409 Conflict`
- `422 Unprocessable Entity`

### Error cases

- resume attempted on non-blocked run
- provided paths do not match active `clarify_request`
- required answers still missing
- answer type mismatch
- return target no longer valid due to inconsistent state

### Acceptance criteria

- Resume payload keys are full paths, not leaf aliases.
- Runtime validates provided paths against the active `clarify_request`.
- Runtime can re-block with a new `clarify_request` if sufficiency is still not reached.
- Resume never bypasses Router or the original `return_to` node.

---

## 3.4 GET `/runs/:run_id/trace`

Fetch traceable blocker and execution evidence for inspection.

### Response — 200 OK

```json
{
  "run": {
    "run_id": "run_23986a54ac08",
    "task_type": "Request",
    "status": "completed"
  },
  "violations": [
    {
      "code": "classification_conflict",
      "message": "request_kind was not fixed at first pass.",
      "severity": "warn",
      "source_node": "Classify",
      "blocking": true
    }
  ],
  "clarify_history": [
    {
      "source_node": "Classify",
      "blocking_reason": "classification_conflict",
      "resolved_paths": [
        "/intent/request_kind",
        "/operation/intent"
      ]
    }
  ],
  "execution_record": {
    "intent_type": "Request",
    "refs": {
      "diagram_pack": "diagram_pack.md",
      "contract_pack": "contract_pack.md",
      "ops_pack": []
    },
    "actions": [
      {
        "operation_name": "submit_record",
        "status": "executed"
      }
    ],
    "blocker": null,
    "resolved_paths": [
      "/intent/request_kind",
      "/operation/intent"
    ],
    "result": "success"
  },
  "context_snapshot": {
    "context_snapshot_id": "cs_20260309_001",
    "active_pack_set": [
      "diagram_pack.md",
      "contract_pack.md"
    ],
    "active_policy_set": [],
    "environment": "local",
    "model_info": {
      "provider": "openai_compatible",
      "model": "gpt-4.1-mini"
    }
  }
}
```

### Status codes

- `200 OK`
- `404 Not Found`

### Error cases

- missing evidence for completed run
- unknown `run_id`

### Acceptance criteria

- The trace can explain why a blocker was raised and how it was resolved.
- The trace includes both execution record and context snapshot references.
- The trace does not depend on raw conversation replay for inspection.

---

## 3.5 GET `/contracts/operations`

Fetch operation catalog entries used by runtime nodes for candidate selection, slot requirements, and user-facing clarification.

### Query parameters draft

- `intent_type` optional
- `request_kind` optional
- `q` optional semantic query

### Response — 200 OK

```json
{
  "operations": [
    {
      "operation_name": "submit_record",
      "title": "Submit record",
      "description": "Submit a prepared record through a governed execution path.",
      "user_labels": [
        "submit this",
        "finalize this item",
        "send this workflow"
      ],
      "disambiguation_examples": [
        {
          "when_user_says": "submit this",
          "interpretation": "submit_record"
        },
        {
          "when_user_says": "create entries first",
          "interpretation": "create_record"
        }
      ],
      "slot_descriptions": {
        "target_id": "Identifier of the object to submit.",
        "confirm_execute": "Final confirmation before execution."
      },
      "slot_reasoning": {
        "target_id": "Needed to bind the action to a concrete governed object.",
        "confirm_execute": "Needed because the policy gate requires explicit approval."
      },
      "required_slots": [
        "target_id",
        "confirm_execute"
      ],
      "blocked_conditions": [
        {
          "code": "missing_required_slot",
          "when": "any required slot is absent"
        },
        {
          "code": "policy_confirmation_required",
          "when": "confirm_execute is not true"
        }
      ],
      "execution_contract": {
        "method": "POST",
        "path": "/internal/records/submit",
        "input_schema_ref": "#/components/schemas/SubmitRecordInput",
        "output_schema_ref": "#/components/schemas/SubmitRecordOutput"
      }
    }
  ]
}
```

### Status codes

- `200 OK`

### Error cases

- catalog unavailable
- invalid query parameter

### Acceptance criteria

- Catalog entries are usable for both candidate operation selection and blocker-driven clarification.
- Response includes not only executable contract info but also disambiguation and slot explanation metadata.
- Runtime nodes do not need hand-authored prompt text per operation to ask basic clarification questions.
- The catalog may support LLM-based candidate generation, but execution eligibility must still be grounded to catalog or contract excerpt metadata.

---

## 4. Proposed ContractCatalog Entry Format

This section is the important addition beyond a plain REST draft.
It is the shape that should later be reflected in implementation and, if needed, in LAW.

```json
{
  "operation_name": "submit_record",
  "title": "Submit record",
  "description": "Submit a prepared record through a governed execution path.",
  "intent_types": ["Request"],
  "request_kinds": ["action"],
  "user_labels": [
    "submit this",
    "finalize this item",
    "send this workflow"
  ],
  "disambiguation_examples": [
    {
      "when_user_says": "submit this",
      "interpretation": "submit_record"
    }
  ],
  "slot_descriptions": {
    "target_id": "Identifier of the object to submit."
  },
  "slot_reasoning": {
    "target_id": "Needed to bind the action to a concrete governed object."
  },
  "required_slots": ["target_id", "confirm_execute"],
  "blocked_conditions": [
    {
      "code": "missing_required_slot",
      "when": "any required slot is absent",
      "blocking": true
    }
  ],
  "clarify_templates": {
    "slot_filling": {
      "goal": "Collect the required execution slots.",
      "success_condition": {
        "all_required_answers_present": true
      }
    }
  },
  "execution_contract": {
    "method": "POST",
    "path": "/internal/records/submit",
    "input_schema_ref": "#/components/schemas/SubmitRecordInput",
    "output_schema_ref": "#/components/schemas/SubmitRecordOutput"
  },
  "evidence_defaults": {
    "record_operation": true,
    "record_refs": true
  }
}
```

### Why these extra fields matter

The extra fields are needed because the runtime does more than invoke APIs.
It must also:

- narrow candidate operations during classification,
- explain why execution is blocked,
- ask the minimum missing question set,
- resume without hidden conversational context.

Without these fields, nodes fall back to ad hoc prompt writing, which pushes logic into node-specific prompt engineering.

These fields are intended to support LLM-based candidate generation and contract grounding.
They are not a requirement to replace LLM interpretation with legacy rule-based language parsing.

---

## 5. Contract-Level Open Questions for Step 2

The following points should be confirmed in Step 2 because they affect implementation risk.

1. Does one run allow multiple sequential `clarify_request` rounds without creating a child run?
2. Is `run_id` identical to `state_id`, or should they remain separate identifiers?
3. Should `/contracts/operations` expose raw internal execution paths, or only runtime-safe metadata?
4. Should `answer_metadata` be mandatory, or optional in MVP?
5. Is `candidate_answers` ordered and confidence-bearing, or purely illustrative?
6. Should trace include full clarify history or only resolved summaries?
7. How should domain-specific operation catalogs be packaged relative to the framework-generic runtime contract?

---

## 6. Recommended Additions to Contract Pack Structure

To support the intended `ContractCatalog` format, the Contract Pack should explicitly allow these fields in addition to normal API contract items:

- `user_labels`
- `disambiguation_examples`
- `slot_descriptions`
- `slot_reasoning`
- `blocked_conditions`
- `clarify_templates`
- `evidence_defaults`

These are not decoration.
They are part of the reproducible runtime contract because they make blocker construction and resume behavior explicit.

---

## 7. Alignment Notes

This draft follows LAW Step 1.7 by providing endpoint in/out samples, status codes, error cases, and acceptance criteria.
It also reflects the runtime view that input classification, executed actions, refs, and execution context must be inspectable from execution records rather than chat logs.

---

## Appendix A — Domain Customization Example: Expense Reimbursement

This appendix illustrates how a governed application network can specialize the framework-generic contract.
It is not the normative core of the Contract Pack.

### A.1 Example user input

```json
{
  "input_text": "Please create this month's expense items from the attached receipts and submit them.",
  "attachments": [
    {
      "attachment_id": "att_001",
      "filename": "receipts_2026_03.zip"
    }
  ],
  "operator_mode": "ai"
}
```

### A.2 Example operation entries

```json
[
  {
    "operation_name": "create_expense_items",
    "title": "Create expense items",
    "user_labels": [
      "make expense rows",
      "create expense items",
      "turn receipts into expense entries"
    ],
    "required_slots": ["period", "employee_id", "attachment_ids"]
  },
  {
    "operation_name": "submit_expense_claim",
    "title": "Submit expense claim",
    "user_labels": [
      "submit expense claim",
      "apply expense reimbursement",
      "send expense report"
    ],
    "required_slots": ["period", "employee_id", "confirm_submit"]
  }
]
```

### A.3 Example internal execution contracts

#### POST `/internal/expense_items/create_from_receipts`

```json
{
  "period": "2026-03",
  "employee_id": "emp_001",
  "attachment_ids": ["att_001", "att_002"]
}
```

#### POST `/internal/expense_claims/submit`

```json
{
  "period": "2026-03",
  "employee_id": "emp_001",
  "confirm_submit": true
}
```

### A.4 Why this stays in the appendix

Expense reimbursement is a strong first governed application example, but the framework's core promise is broader:

- a single AI-facing entry point,
- governed compression of ambiguous requests,
- blocker-driven clarification,
- resumable execution with evidence.

Therefore expense examples should demonstrate specialization, not define the framework's main contract surface.

---

## Draft Decision

This Contract Pack is suitable as a Step 1.7 draft.
It is intentionally stricter than a normal CRUD API draft because the runtime needs contracts for:

- execution,
- clarification,
- resumption,
- evidence.

The next step should be Step 2 question resolution, not implementation.
