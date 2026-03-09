# Delta Pack — ClarifyRequest-Centered Runtime Refactor

## 1. Why

The current runtime hides too much blocker meaning inside node-specific missing-field lists and prompt text.
This makes Clarify repetitive, weakly explainable, and structurally overloaded.

This delta exists to make blocker semantics explicit, keep nodes as state compressors, and preserve Markov-style reproducibility through clearer state, transitions, and evidence.

## 2. What

Implement the following changes only:

1. Add `ClarifyRequest` and `ClarifyResult` as first-class runtime/state objects.
2. Refactor `ClassifyNode` to emit structured `clarify_request` when classification cannot advance.
3. Refactor `FeasibilityCheckNode` to emit structured `clarify_request` when execution preconditions are not met.
4. Simplify `ClarifyNode` so it reads `clarify_request`, collects path-preserving answers, and returns `clarify_result`.
5. Change resume API and UI so answers preserve full schema paths.
6. Route unclear or insufficient answer normalization back to `return_to` node instead of keeping interpretation inside Clarify.
7. Extend `Execution Record` to include resolved clarify paths for MVP.
8. Extend `ContractCatalog` with minimal clarification-support metadata required by the Spec Pack.
9. Keep candidate operation resolution scoped to a single app context in MVP.
10. Support attachment retention on run creation, and only add attachment-based candidate extraction if feasible through the existing OpenAI API path without external services.
11. Treat natural-language candidate extraction as LLM-first, while keeping execution eligibility grounded to ContractCatalog or contract excerpt.

## 3. Non-target

Do not change the following in this turn:

1. Do not redesign Governance Runtime as a whole.
2. Do not make Router inspect raw free text for routing decisions.
3. Do not add multi-app candidate resolution inside one candidate set.
4. Do not add third-party attachment parsing services.
5. Do not add unrelated domain features.
6. Do not broaden Ops Pack scope beyond what this delta directly requires.

## 4. Acceptance Criteria

1. A blocked run exposes a structured `clarify_request` with goal, blocking reason, required answers, and success condition.
2. `ClassifyNode` and `FeasibilityCheckNode` can each generate a structured clarify blocker without relying on prompt-only missing-field semantics.
3. `ClarifyNode` returns path-preserving `answers_by_path`.
4. If Clarify cannot confidently normalize an answer, control returns to `return_to` node for final judgment.
5. Resume UI and API preserve full schema paths end-to-end.
6. `Router` remains state-based and does not route using raw user text.
7. `Execution Record` stores resolved clarify paths when clarification occurs.
8. `ContractCatalog` includes required MVP clarification-support metadata.
9. Existing tests are preserved or updated so that contract-driven behavior is verified without reducing coverage.

## 5. Migration

Migration is required at the application/state-schema level.

Expected migration shape:

- add shared schema types
- adapt runtime state storage
- adapt clarify/resume payloads
- preserve compatibility only as a temporary shim if necessary

No external data migration or infrastructure migration is required in this delta.
