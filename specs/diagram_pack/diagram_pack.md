# Diagram Pack: Markov Governance Framework Demo

本Diagram Packは、Markov Governance Framework の「動くデモ」を作るための構造（一次情報）を固定する。  
ノードは state transformer、遷移はネットワークが統制する。fileciteturn0file0

---

## 1. Usecase

### UC-01 Run governance network
- Actor: Human（社長/モデリング担当）
- 目的: 入力を1つの入口から流し、分類・ゲート・実行・監査までを trace と evidence で確認する
- 成功: UIで trace と evidence を閲覧でき、policy block / clarify / success を再現できる

---

## 2. Domain / Data Model

### 2.1 NodeState v0（要約）
- state_id
- task_type
- input_text
- working_memory
- metadata
- violations
- missing_fields
- return_to
- counters
- evidence_refs
- ext

詳細は framework draft の NodeState v0 に準拠する。


### 2.2 Intent / Spec reference（Phase A）

- `intent_type`: `Query | Request | Incident | Command`（固定）
- `request_kind`: `action | info`（intent_type が Request のとき必須）
- `referenced_packs`: Classify が決定した参照Pack集合（例: `spec_pack`, `diagram_pack` ...）
- `spec_refs`: 内部Spec照会が生成した根拠ポインタ（Pack path + section anchor）

保存場所（推奨）:
- `NodeState.working_memory.intent_details`
- `NodeState.working_memory.referenced_packs`
- `NodeState.metadata.spec_refs`
- Evidence（execution_record.refs.spec_refs）にも必ず残す
fileciteturn0file0

---

## 3. Runtime Structure（クラス図）

mermaid

```mermaid
classDiagram
direction LR

class NodeState
class EvidenceStore
class BaseNode
class Router

class IntakeNode
class ClassifyNode
class ClarifyNode
class FeasibilityCheckNode
class PolicyGateNode
class ExecuteNode
class VerifyNode
class AuditNode

BaseNode <|-- IntakeNode
BaseNode <|-- ClassifyNode
BaseNode <|-- ClarifyNode
BaseNode <|-- FeasibilityCheckNode
BaseNode <|-- PolicyGateNode
BaseNode <|-- ExecuteNode
BaseNode <|-- VerifyNode
BaseNode <|-- AuditNode

BaseNode --> NodeState
AuditNode --> EvidenceStore
BaseNode --> EvidenceStore
Router --> BaseNode
Router --> NodeState
```

---

## 4. State Transition（状態遷移）

```mermaid
stateDiagram-v2
direction LR

state Start
state Intake
state Classify
state FeasibilityCheck
state Clarify
state PolicyGate
state Execute
state Verify
state Audit
state Done
state Fail

Start --> Intake
Intake --> Classify

Classify --> FeasibilityCheck
FeasibilityCheck --> PolicyGate
PolicyGate --> Execute
Execute --> Verify
Verify --> Audit
Audit --> Done

Classify --> Clarify
FeasibilityCheck --> Clarify
PolicyGate --> Clarify
Execute --> Clarify
Verify --> Clarify

Clarify --> Classify
Clarify --> FeasibilityCheck
Clarify --> PolicyGate
Clarify --> Execute
Clarify --> Verify

PolicyGate --> Fail
Execute --> Fail
Verify --> Fail
```

補足:
- Clarify の復帰先は `return_to` で固定（Router が強制）。復帰先は原則 `FeasibilityCheck`（Requestの必須スロット充足チェック）を想定する。fileciteturn0file0
- No Skip は Router と allowed transitions で担保する。fileciteturn0file0

---

## 5. Screen Responsibility Map（UI導線）

operator: Human

```mermaid
flowchart TD
  A[Screen input] --> B[Action run]
  B --> C[Screen result]
  C --> D[Action open evidence]
  D --> E[Screen evidence json]
  C --> A
```

- Screen input
  - Single Surface Input（テキスト）
  - Submit
- Screen result
  - trace（node history）
  - state summary
  - evidence links
- Screen evidence json
  - context snapshot
  - execution records list

---

## 6. API Surface（概念）

- POST /api/runs
- GET /api/runs/:run_id
- GET /api/runs/:run_id/evidence/context
- GET /api/runs/:run_id/evidence/executions
- GET /health

詳細は Contract Pack に従う。
