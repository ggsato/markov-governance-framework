# Step 1.6 — Diagram Pack vNext for ClarifyRequest-Centered Runtime

## Purpose

This Diagram Pack models the runtime structure for the current delta theme:

- ClarifyRequest becomes a first-class state object
- Nodes remain state compressors
- Clarify resolves blockers rather than owning business interpretation
- Router and Governance Runtime stay minimal
- UI preserves answer paths so the resolved blocker is traceable

This pack is intended for Step 1.7 Contract Draft generation.

---

## 1. Usecase Diagram

```mermaid
flowchart TD
  U1[Human User]
  U2[Modeling Owner]
  A1[Operator AI Runtime]
  A2[Clarify Interface]

  UC1[Submit single surface input]
  UC2[Classify governed intent]
  UC3[Build clarify request]
  UC4[Answer clarify prompt]
  UC5[Resume blocked run]
  UC6[Check feasibility]
  UC7[Policy gate]
  UC8[Execute contract action]
  UC9[Write evidence]
  UC10[Inspect blockers and trace]
  UC11[Review runtime design]

  U1 --> UC1
  U1 --> UC4
  U1 --> UC10
  U2 --> UC11

  A1 --> UC2
  A1 --> UC3
  A1 --> UC5
  A1 --> UC6
  A1 --> UC7
  A1 --> UC8
  A1 --> UC9
  A2 --> UC4

  UC1 --> UC2
  UC2 --> UC3
  UC3 --> UC4
  UC4 --> UC5
  UC5 --> UC6
  UC6 --> UC7
  UC7 --> UC8
  UC8 --> UC9
  UC3 --> UC10
  UC6 --> UC10
```

### Reading note

The key usecase difference is that Clarify is no longer a generic question step.
It exists only when a node emits a blocker with a concrete resume condition.

---

## 2. Domain and Data Model

```mermaid
classDiagram
  direction LR

  class GovernedState {
    state_id
    input_text
    task_type
    violations
    working_memory
    return_to
    context_snapshot_id
    counters
  }

  class Violation {
    code
    message
    severity
    source_node
    blocking
  }

  class IntentDetails {
    request_kind
    candidate_operations
    selected_operation_candidate
    candidate_confidence
    referenced_packs
  }

  class ClarifyRequest {
    source_node
    return_to
    mode
    goal
    blocking_reason
    current_hypothesis
    required_answers
    candidate_answers
    success_condition
  }

  class RequiredAnswer {
    key
    path
    question
    reason
    expected_type
    required
    enum_values
  }

  class ClarifyResult {
    answers_by_path
    answer_metadata
    clarify_round
    user_exit
  }

  class ContractCatalog {
    operation_name
    user_labels
    disambiguation_examples
    slot_descriptions
    slot_reasoning
    required_slots
    blocked_conditions
  }

  class ExecutionRecord {
    intent_type
    refs
    actions
    blocker
    resolved_paths
    result
  }

  class ContextSnapshot {
    active_pack_set
    active_policy_set
    environment
    model_info
  }

  GovernedState o-- Violation
  GovernedState o-- IntentDetails
  GovernedState o-- ClarifyRequest
  GovernedState o-- ClarifyResult
  GovernedState o-- ExecutionRecord
  GovernedState o-- ContextSnapshot
  ClarifyRequest o-- RequiredAnswer
  IntentDetails --> ContractCatalog
  ClarifyResult --> ClarifyRequest
```

### Reading note

The crucial change is explicit separation of:

- violation as what is wrong
- clarify_request as why the run cannot advance
- clarify_result as the path-preserving answer set used on resume

---

## 3. Runtime Flow

```mermaid
flowchart LR
  IN[Single Surface Input]
  CL[Classify]
  FE[Feasibility Check]
  CR[Clarify Request]
  CQ[Clarify Interface]
  RS[Resume]
  PG[Policy Gate]
  EX[Execute]
  AU[Audit and Evidence]
  RT[Router]

  IN --> CL
  CL --> RT
  FE --> RT
  PG --> RT

  RT -->|query| AU
  RT -->|incident or request| AU
  RT -->|needs clarify| CR
  RT -->|go feasibility| FE
  RT -->|go policy gate| PG
  RT -->|go execute| EX

  CR --> CQ
  CQ --> RS
  RS --> CL
  RS --> FE
  PG --> EX
  EX --> AU
```

### Reading note

Router remains minimal.
It does not author prompts or interpret business meaning.
Its job is only to choose the next edge from already-compressed state.

---

## 4. Sequence Diagram for Blocker Resolution

```mermaid
sequenceDiagram
  autonumber
  participant User
  participant Runtime
  participant Classify
  participant Clarify
  participant Feasibility
  participant Policy
  participant Execute
  participant Evidence

  User->>Runtime: submit input
  Runtime->>Classify: create governed state
  Classify->>Classify: infer intent and candidate operations

  alt blocker found in classify
    Classify-->>Runtime: violation and clarify_request
    Runtime->>Clarify: render minimal question set
    Clarify->>User: ask blocker driven questions
    User-->>Clarify: answer by path
    Clarify-->>Runtime: clarify_result
    Runtime->>Classify: resume with clarify_result
    Classify-->>Runtime: updated state
  end

  Runtime->>Feasibility: validate required slots and operation readiness

  alt blocker found in feasibility
    Feasibility-->>Runtime: violation and clarify_request
    Runtime->>Clarify: render slot filling questions
    Clarify->>User: ask required answers
    User-->>Clarify: answer by path
    Clarify-->>Runtime: clarify_result
    Runtime->>Feasibility: resume with clarify_result
    Feasibility-->>Runtime: updated state
  end

  Runtime->>Policy: check approval and prohibition
  Policy-->>Runtime: gate result
  Runtime->>Execute: invoke contract action
  Execute-->>Evidence: write execution record
  Runtime-->>User: result and trace
```

---

## 5. API Surface Diagram

```mermaid
flowchart TD
  UI1[Single Surface Screen]
  UI2[Clarify Resume Screen]
  UI3[Run Result Screen]

  API1[POST /runs]
  API2[GET /runs/:run_id]
  API3[POST /runs/:run_id/resume]
  API4[GET /runs/:run_id/trace]
  API5[GET /contracts/operations]

  UI1 --> API1
  UI2 --> API3
  UI3 --> API2
  UI3 --> API4
  UI2 --> API5
```

### Reading note

The surface is intentionally small. The key addition is a resume endpoint that accepts path-preserving answers rather than loose field names.

---

## 6. Screen Responsibility Map

```mermaid
flowchart TD
  S1[Single Surface Screen\noperator Human to AI]
  S2[Clarify Resume Screen\noperator Hybrid]
  S3[Run Result Screen\noperator Human view]
  S4[Trace and Evidence Panel\noperator Human view]

  R1[Capture natural language input]
  R2[Show current run status]
  R3[Show blocker goal]
  R4[Show blocking reason]
  R5[Collect answers by path]
  R6[Show next node and return target]
  R7[Show final outcome]
  R8[Show violations and resolved paths]
  R9[Show execution record and context snapshot refs]

  S1 --> R1
  S1 --> R2
  S2 --> R3
  S2 --> R4
  S2 --> R5
  S2 --> R6
  S3 --> R7
  S3 --> R8
  S4 --> R9
```

---

## 7. Responsibility Boundary Diagram

```mermaid
flowchart TD
  N1[Intake]
  N2[Classify]
  N3[Feasibility Check]
  N4[Clarify]
  N5[Policy Gate]
  N6[Execute]
  N7[Audit]

  A1[Accept input]
  A2[Infer provisional intent]
  A3[Infer candidate operations]
  A4[State blocker and resume condition]
  A5[Check required slots]
  A6[Render minimal questions]
  A7[Collect answers by path]
  A8[Check approval rules]
  A9[Invoke contract action]
  A10[Write evidence]

  N1 --> A1
  N2 --> A2
  N2 --> A3
  N2 --> A4
  N3 --> A5
  N3 --> A4
  N4 --> A6
  N4 --> A7
  N5 --> A8
  N6 --> A9
  N7 --> A10
```

### Reading note

This boundary is the core design decision:

- Classify and Feasibility Check may emit clarify_request
- Clarify may ask and collect
- Clarify may not become the central business interpreter

---

## 8. Diagram Pack Decision Notes

### Confirmed direction

- ClarifyRequest is a first-class object in state
- ClarifyResult is stored separately and resumes the blocked node
- UI preserves answer path
- Router remains edge selector only
- Classify and Feasibility Check own blocker discovery in their local scope

### Deferred to Contract Draft

- Exact request and response JSON
- Validation error status codes
- Concrete execution action payloads
- Evidence record field schema details

### Deferred to later implementation review

- Whether resume always returns to the same node or may route through Runtime first
- Whether candidate_answers is generated by node logic or contract metadata or both
- Whether trace and evidence are split into separate screens or tabs
