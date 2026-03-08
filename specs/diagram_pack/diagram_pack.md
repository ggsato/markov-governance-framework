# Diagram Pack: Markov Governance Framework Demo

本Diagram Packは、Markov Governance Framework の「動くデモ」を作るための構造（一次情報）を固定する。  
ノードは state transformer、遷移はネットワークが統制する。  
今回の差分では、**Classify-Clarify ループを LLM-backed の中核構造として強化**し、
曖昧入力をそのまま実行に進めず、**候補操作・不足・不確実性を governed state に圧縮**する。

なお、本フレームワークは **LLM を前提**とする。LLM 不在では本デモの意味が成立しない。  
ただし統治レイヤは **特定LLMに依存しない**。既定実装は **OpenAI 互換API** とする。

---

## 1. Usecase

### UC-01 Run governance network
- Actor: Human（社長/モデリング担当）
- operator: AI
- 目的: 入力を1つの入口から流し、分類・明確化・ゲート・実行・監査までを trace と evidence で確認する
- 成功: UIで trace と evidence を閲覧でき、policy block / clarify / success を再現できる

### UC-02 Resolve ambiguous request with clarify loop
- Actor: Human（利用者）
- operator: AI
- 目的: 曖昧な依頼を LLM-backed の Classify-Clarify ループに通し、候補操作・不足情報・不確実性を整理して安全に次段へ渡す
- 成功: 操作未確定のまま execute に進まず、Clarify 回答を metadata 化して resume 後に `return_to` へ戻れる

### UC-03 Fail closed on unresolved ambiguity
- Actor: Human（利用者）
- operator: AI
- 目的: 候補操作が確定できない、または必要条件を満たせない入力を fail-closed に停止させる
- 成功: `needs_clarification` または `failed` で停止し、理由が evidence に残る

---

## 2. Domain / Data Model

### 2.1 NodeState v1（グループ化）

NodeState は「最小の governed state」と「実装上の派生状態・作業状態」を分けて持つ。

#### A. Core governed state
- state_id
- input_text
- task_type
- violations
- metadata.context_snapshot_id
- metadata.cost_context

#### B. Derived operational state
- working_memory.intent_details
  - request_kind
  - candidate_operations
  - selected_operation_candidate
  - candidate_confidence
- missing_fields
- working_memory.uncertain_fields
- return_to
- working_memory.next_node_hint
- working_memory.triage_category_if_failed

#### C. Clarify working state
- counters.clarify_attempts
- working_memory.clarify_goal
- working_memory.clarify_mode
- working_memory.clarify_priority_queue
- working_memory.last_clarify_question
- working_memory.last_clarify_answer
- working_memory.exit_reason

#### D. Evidence linkage
- evidence_refs
- metadata.spec_refs
- working_memory.referenced_packs

補足:
- Core governed state が Markov 的な遷移判断の核である
- Derived / Working は Core を運用可能にするための補助状態である
- 監査の正は Evidence とし、UIは要約表示に留める

### 2.2 Intent / Spec reference / Clarify model

- `intent_type`: `Query | Request | Incident | Command`（固定）
- `request_kind`: `action | info`（intent_type が Request のとき必須）
- `candidate_operations`: Contract Pack を根拠にした候補操作集合
- `selected_operation_candidate`: 現時点で最有力の候補操作
- `candidate_confidence`: 候補確度（0.0 - 1.0）
- `referenced_packs`: Classify が決定した参照Pack集合
- `spec_refs`: 内部Spec照会が生成した根拠ポインタ
- `clarify_mode`: `disambiguation | slot_filling | policy`
- `clarify_goal`: 今回の Clarify が解消すべき最重要論点
- `uncertain_fields`: 候補操作はあるが未確定、または後続ゲートで追加判断が要る項目

保存場所（推奨）:
- `NodeState.working_memory.intent_details`
- `NodeState.working_memory.referenced_packs`
- `NodeState.metadata.spec_refs`
- `NodeState.working_memory.uncertain_fields`
- `NodeState.working_memory.clarify_*`
- Evidence（execution_record.refs.*）にも必ず残す

---

## 3. Runtime Structure（クラス図）

```mermaid
classDiagram
direction LR

class NodeState
class EvidenceStore
class BaseNode
class Router
class LLMClient
class ContractCatalog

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
BaseNode --> EvidenceStore
ClassifyNode --> LLMClient
ClassifyNode --> ContractCatalog
ClarifyNode --> LLMClient
ClarifyNode --> ContractCatalog
FeasibilityCheckNode --> ContractCatalog
AuditNode --> EvidenceStore
Router --> BaseNode
Router --> NodeState
```

補足:
- Classify / Clarify は **LLM-backed** である
- LLMClient は OpenAI 互換を既定実装とするが、統治ネットワークは他の互換LLMへ差し替え可能
- ContractCatalog は Contract Pack の操作一覧・必須条件・blocked condition を参照する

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
Classify --> Clarify
Classify --> Fail

FeasibilityCheck --> PolicyGate
FeasibilityCheck --> Clarify
FeasibilityCheck --> Fail

PolicyGate --> Execute
PolicyGate --> Clarify
PolicyGate --> Fail

Execute --> Verify
Execute --> Clarify
Execute --> Fail

Verify --> Audit
Verify --> Clarify
Verify --> Fail

Clarify --> Classify
Clarify --> FeasibilityCheck
Clarify --> PolicyGate
Clarify --> Fail

Audit --> Done
Audit --> Fail
```

補足:
- Clarify の復帰先は `return_to` で固定し、Router が強制する
- `return_to` の既定は `FeasibilityCheck` だが、Policy Clarify の場合は `PolicyGate` を返してよい
- Clarify は Gate 前専用ではなく、state repair operator として扱う
- No Skip は Router と allowed transitions で担保する

### 4.1 Clarify exit conditions
- `processable`: 必要状態に到達したため `return_to` に復帰
- `reclassify_needed`: 回答で intent / operation 候補が変わったため `Classify` に復帰
- `blocked`: policy または contract により進行不可のため `Fail`
- `unresolved`: bounded steps 内に収束しないため `needs_clarification` 継続または `Fail`
- `user_exit`: ユーザーが終了を選んだため停止

---

## 5. Screen Responsibility Map（UI導線）

operator: Human + AI

```mermaid
flowchart TD
  A[Screen input] --> B[Action run]
  B --> C[Screen result]
  C --> D[Action open evidence]
  D --> E[Screen evidence json]
  C --> F{Need clarify}
  F -->|yes| G[Screen clarify panel]
  G --> H[Action resume]
  H --> C
  F -->|no| A
```

### Screen input
- Single Surface Input（テキスト）
- LLM設定表示
  - provider
  - model
  - base_url
- Submit

### Screen result
- trace（node history）
- state summary
  - task_type
  - violations
  - selected_operation_candidate
  - missing_fields
  - uncertain_fields
  - counters
- clarify summary
  - clarify_mode
  - clarify_goal
- evidence links

### Screen clarify panel
- last_clarify_question を表示
- 回答入力欄
- Resume
- Exit

### Screen evidence json
- context snapshot
- execution records list
- classify / clarify の refs
  - spec_refs
  - referenced_packs
  - contract candidate refs

---

## 6. API Surface（概念）

- POST /api/runs
- GET /api/runs/:run_id
- POST /api/runs/:run_id/resume
- GET /api/runs/:run_id/evidence/context
- GET /api/runs/:run_id/evidence/executions
- GET /health

詳細は Contract Pack に従う。
