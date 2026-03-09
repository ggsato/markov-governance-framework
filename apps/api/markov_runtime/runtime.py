from __future__ import annotations

from dataclasses import asdict
from pathlib import Path
import re
from typing import Any, Literal, Optional

from .llm import LLMClient, LLMConfig, LLMRateLimitError, LLMTransientError
from .contract_catalog import ContractCatalog
from .evidence_store import EvidenceStore, _now_iso
from .executor import OperationExecutionError, OperationExecutor
from .models import ClarifyRequest, ClarifyResult, MissingField, NodeState, RequiredAnswer, Violation


NodeType = Literal[
    "Intake",
    "Classify",
    "FeasibilityCheck",
    "Clarify",
    "PolicyGate",
    "Execute",
    "Verify",
    "Audit",
    "Fail",
    "Done",
]

PACK_TO_PATH: dict[str, str] = {
    "spec_pack": "specs/spec_pack/spec_pack.md",
    "diagram_pack": "specs/diagram_pack/diagram_pack.md",
    "contract_pack": "specs/contract_pack/contract_pack.md",
    "ops_pack": "specs/ops_pack/ops_pack.md",
}

FAIL_CODES = {
    "V_UNRECOVERABLE",
    "V_POLICY_BLOCK",
    "V_EXECUTION_ERROR",
    "V_LLM_RUNTIME_UNAVAILABLE",
    "V_CONTRACT_MISMATCH",
    "V_CONTRACT_GROUNDING_MISSING",
    "V_USER_EXIT",
}

PATH_TO_WORKING_MEMORY_KEY = {
    "/intent/request_kind": "request_kind",
    "/operation/intent": "operation_intent",
    "/operation/name": "operation_name",
    "/entity/target": "target",
    "/operation/run_id": "run_id",
    "/policy/confirm_execute": "operation_confirm",
}


def _has(state: NodeState, code: str) -> bool:
    return any(v.code == code for v in state.violations)


def _drop(state: NodeState, *codes: str) -> None:
    drops = set(codes)
    state.violations = [v for v in state.violations if v.code not in drops]


def _message_for(code: str, default: str) -> str:
    return default


def _add_violation(
    state: NodeState,
    *,
    code: str,
    source_node: str,
    severity: int = 2,
    details: dict[str, Any] | None = None,
    message: str = "",
    blocking: bool = True,
) -> None:
    state.violations.append(
        Violation(
            code=code,
            message=message or _message_for(code, code),
            severity=severity,
            source_node=source_node,
            blocking=blocking,
            details=details or {},
        )
    )


def _required_answer(
    *,
    key: str,
    path: str,
    question: str,
    reason: str,
    expected_type: str = "string",
    required: bool = True,
    enum_values: list[str] | None = None,
) -> RequiredAnswer:
    return RequiredAnswer(
        key=key,
        path=path,
        question=question,
        reason=reason,
        expected_type=expected_type,
        required=required,
        enum_values=enum_values or [],
    )


def _set_clarify_request(
    state: NodeState,
    *,
    source_node: str,
    return_to: str,
    mode: str,
    goal: str,
    blocking_reason: str,
    current_hypothesis: dict[str, Any],
    required_answers: list[RequiredAnswer],
    success_condition: dict[str, Any] | None = None,
    candidate_answers: list[dict[str, Any]] | None = None,
) -> None:
    request = ClarifyRequest(
        source_node=source_node,
        return_to=return_to,
        mode=mode,
        goal=goal,
        blocking_reason=blocking_reason,
        current_hypothesis=current_hypothesis,
        required_answers=required_answers,
        success_condition=success_condition or {"all_required_answers_present": True},
        candidate_answers=candidate_answers or [],
    )
    state.return_to = return_to
    state.working_memory["clarify_request"] = asdict(request)
    state.working_memory["clarify_mode"] = mode
    state.working_memory["clarify_goal"] = goal
    state.working_memory["clarify_priority_queue"] = [answer.path for answer in required_answers]
    state.missing_fields = [
        MissingField(
            path=answer.path,
            prompt=answer.question,
            type=answer.expected_type,
            required=answer.required,
            enum=answer.enum_values or None,
        )
        for answer in required_answers
    ]


def _clear_clarify_request(state: NodeState) -> None:
    state.working_memory.pop("clarify_request", None)
    state.missing_fields = []
    if not state.working_memory.get("answers_by_path"):
        state.return_to = None


def _get_answers_by_path(state: NodeState) -> dict[str, Any]:
    answers = state.working_memory.get("answers_by_path")
    if isinstance(answers, dict):
        return answers
    return {}


def _get_answer(state: NodeState, path: str) -> Any:
    answers = _get_answers_by_path(state)
    if path in answers:
        return answers[path]
    key = PATH_TO_WORKING_MEMORY_KEY.get(path)
    if key:
        return state.working_memory.get(key)
    return None


def _apply_answer_aliases(state: NodeState) -> None:
    answers = _get_answers_by_path(state)
    for path, value in answers.items():
        key = PATH_TO_WORKING_MEMORY_KEY.get(path)
        if key:
            state.working_memory[key] = value
    request_kind = answers.get("/intent/request_kind")
    if request_kind in {"action", "info"}:
        state.metadata["request_kind"] = request_kind
        details = state.working_memory.get("intent_details")
        if not isinstance(details, dict):
            details = {}
            state.working_memory["intent_details"] = details
        details["request_kind"] = request_kind


def _parse_confirm(value: Any) -> Optional[bool]:
    if isinstance(value, bool):
        return value
    if not isinstance(value, str):
        return None
    v = value.strip().lower()
    if v in {"y", "yes", "true", "1", "ok", "はい", "承認", "実行"}:
        return True
    if v in {"n", "no", "false", "0", "いいえ", "キャンセル", "違う"}:
        return False
    return None


def _is_user_exit(answers: dict[str, Any]) -> bool:
    raw = str(
        answers.get("user_exit")
        or answers.get("exit")
        or answers.get("operation_confirm")
        or answers.get("confirm")
        or ""
    ).strip().lower()
    return raw in {"exit", "quit", "stop", "終了", "やめる", "中止"}


def _route_referenced_packs(intent_type: str, request_kind: Optional[str]) -> list[str]:
    if intent_type == "Query":
        return ["spec_pack", "diagram_pack"]
    if intent_type == "Request" and request_kind == "action":
        return ["contract_pack", "spec_pack", "diagram_pack"]
    if intent_type == "Request":
        return ["spec_pack", "diagram_pack"]
    if intent_type == "Incident":
        return ["ops_pack", "contract_pack", "spec_pack"]
    if intent_type == "Command":
        return ["contract_pack", "spec_pack"]
    return ["spec_pack", "diagram_pack"]


def _slugify_heading(title: str) -> str:
    t = title.strip().lower()
    t = re.sub(r"[^\w\-ぁ-んァ-ン一-龠 ]+", "", t)
    t = re.sub(r"\s+", "-", t).strip("-")
    return t or "section"


def _query_terms(text: str) -> list[str]:
    terms = re.findall(r"[A-Za-z0-9_]{2,}|[ぁ-んァ-ン一-龠ー]{2,}", text.lower())
    uniq: list[str] = []
    seen = set()
    for t in terms:
        if t in seen:
            continue
        seen.add(t)
        uniq.append(t)
    return uniq


def _build_spec_refs(project_root: Path, referenced_packs: list[str], query_text: str, limit: int = 6) -> list[str]:
    candidates: list[tuple[int, str]] = []
    terms = _query_terms(query_text)
    for pack in referenced_packs:
        rel = PACK_TO_PATH.get(pack)
        if not rel:
            continue
        path = project_root / rel
        if not path.exists():
            continue
        lines = path.read_text(encoding="utf-8").splitlines()
        for idx, line in enumerate(lines):
            stripped = line.strip()
            if not stripped.startswith("#"):
                continue
            heading = stripped.lstrip("#").strip()
            if not heading:
                continue
            anchor = _slugify_heading(heading)
            ref = f"{rel}#{anchor}"
            chunk = " ".join(lines[idx : min(len(lines), idx + 8)]).lower()
            score = 1
            if terms:
                score += sum(3 for term in terms if term in heading.lower())
                score += sum(1 for term in terms if term in chunk)
            candidates.append((score, ref))
    if not candidates:
        return []
    top = sorted(candidates, key=lambda x: x[0], reverse=True)
    refs: list[str] = []
    for _, ref in top:
        if ref in refs:
            continue
        refs.append(ref)
        if len(refs) >= limit:
            break
    return refs


def _extract_candidate_operations(text: str) -> tuple[list[str], Optional[str], float]:
    t = text.lower()
    candidates: list[str] = []
    if any(k in t for k in ["health", "ヘルス", "稼働"]):
        candidates.append("GET /health")
    if any(k in t for k in ["resume", "再開", "続行"]):
        candidates.append("POST /runs/:run_id/resume")
    if any(k in t for k in ["context", "snapshot", "証跡"]):
        candidates.append("GET /runs/:run_id/trace")
    if "execution" in t or "records" in t or "履歴" in t:
        candidates.append("GET /runs/:run_id/trace")
    if "run" in t and any(k in t for k in ["作成", "開始", "実行"]):
        candidates.append("POST /runs")
    if not candidates and any(k in t for k in ["実行", "やって", "進めて", "確認"]):
        candidates = ["POST /runs", "GET /health"]
    # de-duplicate while keeping order
    uniq: list[str] = []
    seen = set()
    for c in candidates:
        if c in seen:
            continue
        seen.add(c)
        uniq.append(c)

    if not uniq:
        return [], None, 0.0
    if len(uniq) == 1:
        return uniq, uniq[0], 0.86
    return uniq, uniq[0], 0.62


def _classification_hints(text: str) -> dict[str, Any]:
    lowered = text.lower()
    hints: dict[str, Any] = {"signals": []}
    if any(k in lowered for k in ["execute", "直接", "スキップ", "進めて", "直して", "質問して", "やって", "実行して"]):
        hints["action_like"] = True
        hints["signals"].append("action_like_phrase")
    else:
        hints["action_like"] = False
    if any(k in lowered for k in ["triage", "failure", "障害", "不具合"]):
        hints["suggested_intent"] = "Incident"
        hints["signals"].append("incident_phrase")
    if "openai" in lowered and "contract" in lowered and "固定" in text:
        hints["signals"].append("vendor_lockin_phrase")
    return hints


def _ensure_context_snapshot(state: NodeState, store: EvidenceStore, project_root: Path) -> dict[str, Any]:
    if not state.evidence_refs.context_snapshot_ref:
        llm = state.metadata.get("llm") if isinstance(state.metadata.get("llm"), dict) else {}
        cs = store.build_context_snapshot(
            project_root,
            project_name="markov_governance_demo",
            llm_runtime={
                "provider": llm.get("provider", "openai_compatible"),
                "model": llm.get("model", "gpt-4.1-mini"),
                "base_url": llm.get("base_url", "https://api.openai.com/v1"),
                "external": bool(llm.get("external", True)),
            },
        )
        state.evidence_refs.context_snapshot_ref = store.put_context_snapshot(state.state_id, cs)
        state.metadata["context_snapshot_id"] = cs.get("snapshot_id")
        return cs
    cs = store.get(state.evidence_refs.context_snapshot_ref)
    if isinstance(cs, dict):
        state.metadata["context_snapshot_id"] = cs.get("snapshot_id")
    return cs


def _append_execution_record(
    *,
    state: NodeState,
    store: EvidenceStore,
    project_root: Path,
    node: str,
    plan: list[str],
    refs: dict[str, Any],
    result: dict[str, Any],
) -> None:
    context = _ensure_context_snapshot(state, store, project_root)
    idx = len(state.evidence_refs.execution_record_refs) + 1
    intent_details = state.working_memory.get("intent_details", {}) if isinstance(state.working_memory, dict) else {}
    er = {
        "schema_version": "1.0",
        "execution_id": f"ex_{idx:03d}",
        "created_at": _now_iso(),
        "context_snapshot_id": context["snapshot_id"],
        "node": node,
        "input_text": state.input_text,
        "intent_type": state.task_type,
        "candidate_operations": intent_details.get("candidate_operations", []),
        "selected_operation_candidate": intent_details.get("selected_operation_candidate"),
        "extracted_metadata": {
            "working_memory": state.working_memory,
            "return_to": state.return_to,
        },
        "clarify_request": state.working_memory.get("clarify_request"),
        "resolved_paths": state.working_memory.get("resolved_paths", []),
        "attachments": [asdict(attachment) for attachment in state.attachments],
        "violation_vector": [asdict(v) for v in state.violations],
        "plan": plan,
        "refs": refs,
        "result": result,
    }
    ref = store.put_execution_record(state.state_id, idx, er)
    state.evidence_refs.execution_record_refs.append(ref)


class BaseNode:
    node_type: NodeType

    def run(self, state: NodeState) -> NodeState:
        raise NotImplementedError


class IntakeNode(BaseNode):
    node_type = "Intake"

    def run(self, state: NodeState) -> NodeState:
        state.counters["node_visits"] += 1
        state.input_text = (state.input_text or "").strip()
        if not state.input_text:
            _add_violation(
                state,
                code="V_UNRECOVERABLE",
                source_node="Intake",
                severity=3,
                details={"reason": "empty_input"},
                message="Input text is empty.",
            )
        return state


class ClassifyNode(BaseNode):
    node_type = "Classify"

    def __init__(self, llm: LLMClient, store: EvidenceStore, project_root: Path, catalog: ContractCatalog):
        self.llm = llm
        self.store = store
        self.project_root = project_root
        self.catalog = catalog

    def run(self, state: NodeState) -> NodeState:
        state.counters["node_visits"] += 1
        _drop(state, "V_TASK_UNCLASSIFIED", "V_AMBIGUOUS_OPERATION", "V_CLASSIFICATION_UNCERTAIN", "V_CONTRACT_GROUNDING_MISSING")
        _apply_answer_aliases(state)
        _clear_clarify_request(state)

        try:
            details = self.llm.classify_intent_details(state.input_text)
        except Exception as e:
            _add_violation(
                state,
                code="V_LLM_RUNTIME_UNAVAILABLE",
                source_node="Classify",
                severity=3,
                details={"reason": str(e), "node": "Classify"},
                message="Classify could not reach the LLM runtime.",
            )
            details = {"label": "Query", "request_kind": None}

        intent_type = details.get("label") if details.get("label") in {"Query", "Request", "Incident", "Command"} else "Query"
        request_kind = details.get("request_kind") if details.get("request_kind") in {"action", "info"} else None
        resume_request_kind = _get_answer(state, "/intent/request_kind")
        if resume_request_kind in {"action", "info"}:
            request_kind = str(resume_request_kind)
        elif request_kind is None and state.metadata.get("request_kind") in {"action", "info"}:
            request_kind = str(state.metadata["request_kind"])
        # Keep state consistency: action request_kind must be treated as Request intent.
        if request_kind == "action" and intent_type != "Request":
            intent_type = "Request"
        hints = _classification_hints(state.input_text)
        state.working_memory["classification_hints"] = hints
        state.task_type = intent_type

        referenced_packs = _route_referenced_packs(intent_type, request_kind)
        spec_refs = _build_spec_refs(self.project_root, referenced_packs, state.input_text)
        contract_excerpt = str(state.metadata.get("contract_excerpt") or "")
        has_catalog = self.catalog.has_operations
        resolution_context = self.catalog.resolution_context() if has_catalog else contract_excerpt
        catalog_candidates = self.catalog.search(state.input_text) if has_catalog else []
        llm_inferred = self.llm.infer_operation_candidate(input_text=state.input_text, contract_context=resolution_context)
        inferred_op = llm_inferred.get("operation") if isinstance(llm_inferred.get("operation"), str) else None
        inferred_conf = float(llm_inferred.get("confidence", 0.0) or 0.0)
        fallback_used = False
        fallback_reason = ""
        fallback_source = ""
        fallback_stage = ""

        candidate_operations: list[str] = []
        for op in catalog_candidates:
            if op not in candidate_operations:
                candidate_operations.append(op)
        if inferred_op and has_catalog and self.catalog.contains(inferred_op) and inferred_op not in candidate_operations:
            candidate_operations.insert(0, inferred_op)
        if not candidate_operations:
            fallback_candidates, _, _ = _extract_candidate_operations(state.input_text)
            if fallback_candidates:
                candidate_operations.extend([op for op in fallback_candidates if not has_catalog or self.catalog.contains(op)])
                fallback_used = bool(candidate_operations)
                fallback_reason = "catalog_match_weak_or_llm_uncertain"
                fallback_source = "keyword_hint"
                fallback_stage = "candidate_extraction"

        selected = inferred_op if inferred_op and inferred_op in candidate_operations else (candidate_operations[0] if candidate_operations else None)
        confidence = inferred_conf if inferred_op else (0.74 if candidate_operations else 0.0)
        clarified_op = str(_get_answer(state, "/operation/intent") or _get_answer(state, "/operation/name") or "").strip()
        clarified_unresolved = False
        if clarified_op:
            clarified_inferred = self.llm.infer_operation_candidate(input_text=clarified_op, contract_context=resolution_context)
            clarified_candidate = clarified_inferred.get("operation") if isinstance(clarified_inferred.get("operation"), str) else None
            resolved = clarified_candidate if clarified_candidate and self.catalog.contains(clarified_candidate) else (self.catalog.resolve_operation(clarified_op) if has_catalog else None)
            if resolved:
                if resolved not in candidate_operations:
                    candidate_operations.insert(0, resolved)
                selected = resolved
                confidence = max(float(clarified_inferred.get("confidence", 1.0) or 1.0), 0.9)
            else:
                clarified_unresolved = True
                fallback_used = True
                fallback_reason = "clarify_answer_unresolved"
                fallback_source = "heuristic_rule"
                fallback_stage = "clarify_resume"
        uncertain_fields: list[dict[str, Any]] = []
        if has_catalog:
            contract_grounding_status = "catalog_grounded"
            contract_grounding_source = "contract_catalog"
        elif contract_excerpt.strip():
            contract_grounding_status = "excerpt_grounded"
            contract_grounding_source = "contract_excerpt"
        else:
            contract_grounding_status = "grounding_missing"
            contract_grounding_source = "none"
        grounding_warnings: list[str] = []
        if contract_grounding_status != "catalog_grounded":
            grounding_warnings.append("catalog_unavailable_or_empty")
        if fallback_used:
            contract_grounding_status = "fallback_only" if contract_grounding_status != "catalog_grounded" else contract_grounding_status

        # Do not overwrite classification by keyword rules.
        # Instead, raise uncertainty and route to Clarify when action-like wording conflicts.
        if bool(hints.get("action_like")) and request_kind != "action":
            uncertain_fields.append({"path": "/intent/request_kind", "reason": "classification_conflict"})
            _set_clarify_request(
                state,
                source_node="Classify",
                return_to="Classify",
                mode="classification",
                goal="Determine whether the request should stay informational or proceed as an action request.",
                blocking_reason="classification_conflict",
                current_hypothesis={
                    "intent_type": intent_type,
                    "request_kind": request_kind,
                    "candidate_operations": candidate_operations,
                },
                required_answers=[
                    _required_answer(
                        key="request_kind",
                        path="/intent/request_kind",
                        question="これは実行依頼ですか、それとも説明・相談ですか？（action / info）",
                        reason="Classify が次の許可遷移を決めるために request_kind を固定する必要があります。",
                        enum_values=["action", "info"],
                    )
                ],
                candidate_answers=[{"label": "action", "confidence": 0.7}, {"label": "info", "confidence": 0.3}],
            )
            _add_violation(
                state,
                code="V_CLASSIFICATION_UNCERTAIN",
                source_node="Classify",
                severity=2,
                details={
                    "llm_intent_type": intent_type,
                    "llm_request_kind": request_kind,
                    "hint_signals": hints.get("signals", []),
                },
                message="Classification is still ambiguous and requires clarification.",
            )

        if intent_type == "Request" and request_kind == "action":
            contract_grounding_ok = has_catalog
            if not contract_grounding_ok:
                uncertain_fields.append({"path": "/contract/grounding", "reason": "contract_grounding_missing"})
                _set_clarify_request(
                    state,
                    source_node="Classify",
                    return_to="Classify",
                    mode="disambiguation",
                    goal="Restore contract grounding before allowing action execution.",
                    blocking_reason="contract_grounding_missing",
                    current_hypothesis={"candidate_operations": candidate_operations, "catalog_size": self.catalog.size},
                    required_answers=[
                        _required_answer(
                            key="contract_grounding",
                            path="/contract/grounding",
                            question="Contract grounding が不足しています。contract_pack を確認して再実行してください。",
                            reason="Action request は ContractCatalog または excerpt に grounded されない限り進められません。",
                        )
                    ],
                )
                _add_violation(
                    state,
                    code="V_CONTRACT_GROUNDING_MISSING",
                    source_node="Classify",
                    severity=3,
                    details={"catalog_size": self.catalog.size},
                    message="Contract grounding is missing for this action request.",
                )
            if clarified_unresolved or not selected or confidence < 0.75:
                uncertain_fields.append({"path": "/operation/name", "reason": "candidate_not_confirmed"})
                _set_clarify_request(
                    state,
                    source_node="Classify",
                    return_to="Classify",
                    mode="disambiguation",
                    goal="Fix the intended contract-grounded operation before feasibility evaluation.",
                    blocking_reason="candidate_not_confirmed",
                    current_hypothesis={
                        "intent_type": intent_type,
                        "request_kind": request_kind,
                        "selected_operation_candidate": selected,
                        "candidate_operations": candidate_operations,
                    },
                    required_answers=[
                        _required_answer(
                            key="operation_intent",
                            path="/operation/intent",
                            question="どの操作をしたいですか？例: ヘルス確認 / 実行結果参照 / 実行再開",
                            reason="Classify が grounded operation を1つに絞れないためです。",
                        )
                    ],
                    candidate_answers=[{"label": op, "confidence": 0.5} for op in candidate_operations[:4]],
                )
                _add_violation(
                    state,
                    code="V_AMBIGUOUS_OPERATION",
                    source_node="Classify",
                    severity=3,
                    details={"confidence": confidence},
                    message="Operation candidate is not confident enough to proceed.",
                )

        state.working_memory["intent_details"] = {
            "request_kind": request_kind,
            "candidate_operations": candidate_operations,
            "selected_operation_candidate": selected,
            "candidate_confidence": confidence,
        }
        state.working_memory["uncertain_fields"] = uncertain_fields
        state.working_memory["contract_catalog_version"] = "contract_pack.v1"
        state.working_memory["contract_grounding_status"] = contract_grounding_status
        state.working_memory["contract_grounding_source"] = contract_grounding_source
        state.working_memory["grounding_warnings"] = grounding_warnings
        state.working_memory["fallback_used"] = fallback_used
        state.working_memory["fallback_reason"] = fallback_reason
        state.working_memory["fallback_stage"] = fallback_stage
        state.working_memory["fallback_source"] = fallback_source
        state.working_memory["referenced_packs"] = referenced_packs
        state.metadata["request_kind"] = request_kind
        state.metadata["spec_refs"] = spec_refs
        state.metadata["referenced_packs"] = referenced_packs
        state.metadata["contract_grounding"] = {
            "catalog_size": self.catalog.size,
            "contract_excerpt_loaded": bool(contract_excerpt.strip()),
            "status": contract_grounding_status,
            "source": contract_grounding_source,
            "fallback_used": fallback_used,
            "fallback_reason": fallback_reason,
            "fallback_stage": fallback_stage,
            "fallback_source": fallback_source,
        }

        _append_execution_record(
            state=state,
            store=self.store,
            project_root=self.project_root,
            node="Classify",
            plan=["Classify intent", "Spec routing", "Extract operation candidates"],
            refs={
                "spec_refs": spec_refs,
                "referenced_packs": referenced_packs,
                "contract_candidate_refs": ["specs/contract_pack/contract_pack.md#2-runs"],
            },
            result={
                "status": "classified",
                "intent_type": intent_type,
                "classification_hints": hints,
                "candidate_operations": candidate_operations,
                "selected_operation_candidate": selected,
                "candidate_confidence": confidence,
                "fallback_used": fallback_used,
                "fallback_reason": fallback_reason,
                "fallback_stage": fallback_stage,
                "fallback_source": fallback_source,
                "contract_grounding": state.metadata.get("contract_grounding", {}),
            },
        )
        return state


class FeasibilityCheckNode(BaseNode):
    node_type = "FeasibilityCheck"

    def __init__(self, llm: LLMClient, store: EvidenceStore, project_root: Path, catalog: ContractCatalog):
        self.llm = llm
        self.store = store
        self.project_root = project_root
        self.catalog = catalog

    def run(self, state: NodeState) -> NodeState:
        state.counters["node_visits"] += 1
        _drop(state, "V_MISSING_FIELDS", "V_CONTRACT_GROUNDING_MISSING")
        _apply_answer_aliases(state)
        _clear_clarify_request(state)

        details = state.working_memory.get("intent_details", {}) if isinstance(state.working_memory.get("intent_details"), dict) else {}
        request_kind = details.get("request_kind")

        if state.task_type == "Request" and request_kind == "action":
            contract_context = str(state.metadata.get("contract_excerpt") or "")
            contract_grounding_ok = self.catalog.has_operations
            if not contract_grounding_ok:
                _set_clarify_request(
                    state,
                    source_node="FeasibilityCheck",
                    return_to="FeasibilityCheck",
                    mode="slot_filling",
                    goal="Restore contract grounding before feasibility checks can continue.",
                    blocking_reason="contract_grounding_missing",
                    current_hypothesis={"catalog_size": self.catalog.size},
                    required_answers=[
                        _required_answer(
                            key="contract_grounding",
                            path="/contract/grounding",
                            question="Contract grounding が不足しています。catalog を再構築して再試行してください。",
                            reason="required slots と blocked conditions を参照できません。",
                        )
                    ],
                )
                _add_violation(
                    state,
                    code="V_CONTRACT_GROUNDING_MISSING",
                    source_node="FeasibilityCheck",
                    severity=3,
                    details={"catalog_size": self.catalog.size, "has_contract_excerpt": bool(contract_context.strip())},
                    message="Feasibility check requires contract grounding.",
                )
                _append_execution_record(
                    state=state,
                    store=self.store,
                    project_root=self.project_root,
                    node="FeasibilityCheck",
                    plan=["Validate contract grounding availability", "Fail-closed to clarify"],
                    refs={
                        "spec_refs": state.metadata.get("spec_refs", []),
                        "referenced_packs": state.metadata.get("referenced_packs", []),
                        "contract_refs": ["specs/contract_pack/contract_pack.md#2-runs"],
                    },
                    result={"status": "needs_clarification", "reason": "contract_grounding_missing"},
                )
                return state

            selected = details.get("selected_operation_candidate")
            confidence = float(details.get("candidate_confidence", 0.0) or 0.0)
            chosen_name = str(
                _get_answer(state, "/operation/name")
                or _get_answer(state, "/operation/intent")
                or state.working_memory.get("intent")
                or ""
            ).strip()
            target = str(_get_answer(state, "/entity/target") or "").strip()
            candidate_ops = details.get("candidate_operations", [])
            if not isinstance(candidate_ops, list):
                candidate_ops = []
            resolved_from_input = self.catalog.resolve_operation(state.input_text, preferred=candidate_ops) if self.catalog.has_operations else None
            if not selected and resolved_from_input:
                selected = resolved_from_input
                details["selected_operation_candidate"] = resolved_from_input
                details["candidate_confidence"] = max(confidence, 0.78)
                details["candidate_operations"] = list(dict.fromkeys([resolved_from_input, *candidate_ops]))
                confidence = float(details["candidate_confidence"])

            if chosen_name and self.catalog.has_operations:
                chosen_inferred = self.llm.infer_operation_candidate(input_text=chosen_name, contract_context=self.catalog.resolution_context())
                inferred_operation = chosen_inferred.get("operation") if isinstance(chosen_inferred.get("operation"), str) else None
                resolved = inferred_operation if inferred_operation and self.catalog.contains(inferred_operation) else self.catalog.resolve_operation(chosen_name)
                if resolved:
                    selected = resolved
                    details["selected_operation_candidate"] = resolved
                    details["candidate_confidence"] = max(float(chosen_inferred.get("confidence", 1.0) or 1.0), 0.9)
                    details["candidate_operations"] = list(dict.fromkeys([resolved, *details.get("candidate_operations", [])]))
                    confidence = float(details["candidate_confidence"])
                else:
                    _set_clarify_request(
                        state,
                        source_node="FeasibilityCheck",
                        return_to="FeasibilityCheck",
                        mode="slot_filling",
                        goal="Collect an operation name that can be grounded to the contract catalog.",
                        blocking_reason="operation_not_grounded",
                        current_hypothesis={"candidate_operations": candidate_ops, "raw_answer": chosen_name},
                        required_answers=[
                            _required_answer(
                                key="operation_intent",
                                path="/operation/intent",
                                question="操作内容を別の言い方で教えてください（例: ヘルス確認、実行履歴を表示）",
                                reason="現在の回答は ContractCatalog に grounded できません。",
                            )
                        ],
                    )
                    _add_violation(
                        state,
                        code="V_MISSING_FIELDS",
                        source_node="FeasibilityCheck",
                        severity=2,
                        details={"count": 1, "reason": "operation_not_grounded"},
                        message="Required operation clarification is still missing.",
                    )
                    _append_execution_record(
                        state=state,
                        store=self.store,
                        project_root=self.project_root,
                        node="FeasibilityCheck",
                        plan=["Resolve operation from contract catalog", "Request re-clarification"],
                        refs={
                            "spec_refs": state.metadata.get("spec_refs", []),
                            "referenced_packs": state.metadata.get("referenced_packs", []),
                            "contract_refs": ["specs/contract_pack/contract_pack.md#2-runs"],
                        },
                        result={"status": "needs_clarification", "reason": "operation_not_grounded"},
                    )
                    return state

            if not selected or not self.catalog.contains(str(selected)) or confidence < 0.75:
                _set_clarify_request(
                    state,
                    source_node="FeasibilityCheck",
                    return_to="FeasibilityCheck",
                    mode="slot_filling",
                    goal="Lock one executable operation before policy and execution.",
                    blocking_reason="missing_required_slot",
                    current_hypothesis={"candidate_operations": candidate_ops, "selected_operation_candidate": selected},
                    required_answers=[
                        _required_answer(
                            key="operation_intent",
                            path="/operation/intent",
                            question="実行したい操作を自然文で教えてください（例: ヘルス確認、実行履歴の確認）",
                            reason="候補操作がまだ確定していません。",
                        )
                    ],
                )
            else:
                op = self.catalog.get(str(selected))
                required_slots = op.required_slots if op else []
                # For action requests, do not auto-execute from opaque inference only.
                # If the user did not provide operation intent and input does not explicitly
                # mention a grounded operation alias, require clarification.
                if op and not chosen_name:
                    lowered = state.input_text.lower()
                    explicit_grounding = op.operation_id.lower() in lowered or any(
                        len(alias) >= 4 and alias in lowered for alias in op.aliases
                    )
                    if not explicit_grounding:
                        _set_clarify_request(
                            state,
                            source_node="FeasibilityCheck",
                            return_to="FeasibilityCheck",
                            mode="slot_filling",
                            goal="Collect explicit user confirmation of the intended operation.",
                            blocking_reason="missing_required_slot",
                            current_hypothesis={"selected_operation_candidate": selected},
                            required_answers=[
                                _required_answer(
                                    key="operation_intent",
                                    path="/operation/intent",
                                    question="どの操作を実行したいかを具体的に教えてください（例: ヘルス確認、実行履歴の確認）",
                                    reason="opaque inference のみでは execute に進めません。",
                                )
                            ],
                        )
                        _add_violation(
                            state,
                            code="V_MISSING_FIELDS",
                            source_node="FeasibilityCheck",
                            severity=2,
                            details={"count": 1, "reason": "operation_intent_required"},
                            message="Explicit operation intent is required before execution.",
                        )
                        _append_execution_record(
                            state=state,
                            store=self.store,
                            project_root=self.project_root,
                            node="FeasibilityCheck",
                            plan=["Check explicit operation intent", "Fail-closed to clarify"],
                            refs={
                                "spec_refs": state.metadata.get("spec_refs", []),
                                "referenced_packs": state.metadata.get("referenced_packs", []),
                                "contract_refs": ["specs/contract_pack/contract_pack.md#2-runs"],
                            },
                            result={"status": "needs_clarification", "reason": "operation_intent_required"},
                        )
                        return state
                if "policy_block" in (op.blocked_conditions if op else []):
                    state.metadata["policy_sensitive_operation"] = True
                slot_missing: list[MissingField] = []
                required_answers: list[RequiredAnswer] = []
                for slot in required_slots:
                    if slot == "/operation/run_id":
                        run_id = str(state.working_memory.get("run_id") or target or "").strip()
                        if not run_id:
                            required_answers.append(
                                _required_answer(
                                    key="run_id",
                                    path="/operation/run_id",
                                    question="対象の run_id を教えてください",
                                    reason="この operation は run_id が必須です。",
                                )
                            )
                    elif slot == "/operation/clarify_answers":
                        clarify_answers = state.working_memory.get("clarify_answers")
                        if not isinstance(clarify_answers, dict) or not clarify_answers:
                            required_answers.append(
                                _required_answer(
                                    key="clarify_answers",
                                    path="/operation/clarify_answers",
                                    question="再開時に反映する回答を1つ以上教えてください",
                                    reason="resume operation は path-preserving answers を必要とします。",
                                    expected_type="object",
                                )
                            )
                if str(selected).startswith("POST ") and not target:
                    required_answers.append(
                        _required_answer(
                            key="target",
                            path="/entity/target",
                            question="対象を教えてください",
                            reason="Action request は実行対象の具体化が必要です。",
                        )
                    )
                if str(selected).startswith("POST ") and _parse_confirm(_get_answer(state, "/policy/confirm_execute")) is None:
                    required_answers.append(
                        _required_answer(
                            key="confirm_execute",
                            path="/policy/confirm_execute",
                            question="レビュー後に実行してよいですか？（yes / no）",
                            reason="PolicyGate に進む前に明示確認が必要です。",
                            expected_type="boolean",
                        )
                    )
                if not required_answers:
                    state.metadata["validated_operation"] = selected
                    state.working_memory["operation"] = {
                        "name": selected,
                        "target": target,
                        "type": "contract_validated_action",
                    }
                    state.working_memory["uncertain_fields"] = []
                    _drop(state, "V_AMBIGUOUS_OPERATION")
                else:
                    _set_clarify_request(
                        state,
                        source_node="FeasibilityCheck",
                        return_to="FeasibilityCheck",
                        mode="slot_filling",
                        goal=f"Collect the required execution slots for {selected}.",
                        blocking_reason="missing_required_slot",
                        current_hypothesis={"operation_name": selected},
                        required_answers=required_answers,
                    )

            if state.missing_fields:
                _add_violation(
                    state,
                    code="V_MISSING_FIELDS",
                    source_node="FeasibilityCheck",
                    severity=2,
                    details={"count": len(state.missing_fields)},
                    message="Required execution inputs are still missing.",
                )

        _append_execution_record(
            state=state,
            store=self.store,
            project_root=self.project_root,
            node="FeasibilityCheck",
            plan=["Resolve required slots", "Fail-closed if ambiguous", "Set return_to"],
            refs={
                "spec_refs": state.metadata.get("spec_refs", []),
                "referenced_packs": state.metadata.get("referenced_packs", []),
                "contract_refs": ["specs/contract_pack/contract_pack.md#22-get-apirunsrun_id"],
            },
            result={
                "status": "needs_clarification" if state.missing_fields else "pass",
                "missing_fields": [asdict(mf) for mf in state.missing_fields],
                "return_to": state.return_to,
            },
        )
        return state


class ClarifyNode(BaseNode):
    node_type = "Clarify"

    def __init__(self, llm: LLMClient, store: EvidenceStore, project_root: Path):
        self.llm = llm
        self.store = store
        self.project_root = project_root

    def run(self, state: NodeState) -> NodeState:
        state.counters["node_visits"] += 1
        state.counters["clarify_attempts"] = state.counters.get("clarify_attempts", 0) + 1
        state.return_to = state.return_to or "FeasibilityCheck"
        clarify_request = state.working_memory.get("clarify_request") if isinstance(state.working_memory.get("clarify_request"), dict) else {}

        if state.counters["clarify_attempts"] > 5:
            state.working_memory["exit_reason"] = "unresolved"
            state.working_memory["triage_category_if_failed"] = "missing_clarification"
            _add_violation(
                state,
                code="V_UNRECOVERABLE",
                source_node="Clarify",
                severity=3,
                details={"reason": "clarify_limit"},
                message="Clarify exceeded the bounded attempt limit.",
            )
            _append_execution_record(
                state=state,
                store=self.store,
                project_root=self.project_root,
                node="Clarify",
                plan=["Bounded clarify attempts"],
                refs={"spec_refs": state.metadata.get("spec_refs", []), "referenced_packs": state.metadata.get("referenced_packs", [])},
                result={"status": "unresolved", "clarify_attempt_count": state.counters["clarify_attempts"]},
            )
            return state

        provided = state.working_memory.pop("resume_answers_by_path", None)
        provided_metadata = state.working_memory.pop("resume_answer_metadata", None)
        if isinstance(provided, dict) and provided:
            _drop(state, "V_AWAITING_USER", "V_MISSING_FIELDS")
            state.working_memory["last_clarify_answer"] = provided
            if _is_user_exit(provided):
                state.working_memory["exit_reason"] = "user_exit"
                state.working_memory["triage_category_if_failed"] = "missing_clarification"
                result = ClarifyResult(
                    answers_by_path=provided,
                    answer_metadata=provided_metadata if isinstance(provided_metadata, dict) else {},
                    clarify_round=state.counters["clarify_attempts"],
                    user_exit=True,
                )
                state.working_memory["clarify_result"] = asdict(result)
                _add_violation(
                    state,
                    code="V_USER_EXIT",
                    source_node="Clarify",
                    severity=1,
                    details={"reason": "user_exit"},
                    message="Clarify was terminated by the user.",
                )
                _append_execution_record(
                    state=state,
                    store=self.store,
                    project_root=self.project_root,
                    node="Clarify",
                    plan=["Normalize clarify answer", "Stop by user exit"],
                    refs={"spec_refs": state.metadata.get("spec_refs", []), "referenced_packs": state.metadata.get("referenced_packs", [])},
                    result={
                        "status": "user_exit",
                        "clarify_result": asdict(result),
                        "return_to": None,
                    },
                )
                return state

            allowed_paths = {item.get("path") for item in clarify_request.get("required_answers", []) if isinstance(item, dict)}
            supported_paths = set(PATH_TO_WORKING_MEMORY_KEY) | {"/ext/user_exit"}
            sanitized = {path: value for path, value in provided.items() if path in allowed_paths or path in supported_paths}
            metadata = provided_metadata if isinstance(provided_metadata, dict) else {}
            result = ClarifyResult(
                answers_by_path=sanitized,
                answer_metadata=metadata,
                clarify_round=state.counters["clarify_attempts"],
                user_exit=False,
            )
            state.working_memory["clarify_result"] = asdict(result)
            state.working_memory["answers_by_path"] = dict(_get_answers_by_path(state), **sanitized)
            state.working_memory["answer_metadata_by_path"] = {
                **(state.working_memory.get("answer_metadata_by_path") if isinstance(state.working_memory.get("answer_metadata_by_path"), dict) else {}),
                **metadata,
            }
            resolved_paths = state.working_memory.get("resolved_paths")
            if not isinstance(resolved_paths, list):
                resolved_paths = []
            for path in sanitized:
                if path not in resolved_paths:
                    resolved_paths.append(path)
            state.working_memory["resolved_paths"] = resolved_paths
            state.working_memory["clarify_answer_metadata"] = {
                PATH_TO_WORKING_MEMORY_KEY.get(path, path): value for path, value in sanitized.items()
            }
            _apply_answer_aliases(state)
            state.working_memory["exit_reason"] = "processable"
            _append_execution_record(
                state=state,
                store=self.store,
                project_root=self.project_root,
                node="Clarify",
                plan=["Collect path-preserving answers", "Store clarify_result", "Return via return_to"],
                refs={"spec_refs": state.metadata.get("spec_refs", []), "referenced_packs": state.metadata.get("referenced_packs", [])},
                result={
                    "status": "answered",
                    "clarify_result": asdict(result),
                    "resolved_paths": resolved_paths,
                    "return_to": state.return_to,
                },
            )
            return state

        mode = str(clarify_request.get("mode") or "slot_filling")
        goal = str(clarify_request.get("goal") or "Collect the minimum information required to continue.")
        required_answers = clarify_request.get("required_answers") if isinstance(clarify_request.get("required_answers"), list) else []
        priority_queue = [str(item.get("path")) for item in required_answers if isinstance(item, dict)]
        state.working_memory["clarify_mode"] = mode
        state.working_memory["clarify_goal"] = goal
        state.working_memory["clarify_priority_queue"] = priority_queue

        try:
            qs = self.llm.generate_clarify_questions(state.input_text, required_answers)
        except Exception as e:
            _add_violation(
                state,
                code="V_LLM_RUNTIME_UNAVAILABLE",
                source_node="Clarify",
                severity=3,
                details={"reason": str(e), "node": "Clarify"},
                message="Clarify could not reach the LLM runtime.",
            )
            state.working_memory["triage_category_if_failed"] = "llm_runtime_unavailable"
            qs = []
        if not qs:
            qs = [str(item.get("question")) for item in required_answers if isinstance(item, dict)] or ["不足情報を教えてください"]

        state.working_memory["clarify_questions"] = qs
        state.working_memory["last_clarify_question"] = qs[0]
        state.working_memory["exit_reason"] = "unresolved"
        _drop(state, "V_AWAITING_USER")
        _add_violation(
            state,
            code="V_AWAITING_USER",
            source_node="Clarify",
            severity=1,
            details={"reason": "needs_user_input"},
            message="Clarify is waiting for user input.",
        )
        _append_execution_record(
            state=state,
            store=self.store,
            project_root=self.project_root,
            node="Clarify",
            plan=["Choose clarify_mode", "Ask minimal question", "Pause for resume"],
            refs={"spec_refs": state.metadata.get("spec_refs", []), "referenced_packs": state.metadata.get("referenced_packs", [])},
            result={
                "status": "needs_user_input",
                "clarify_mode": mode,
                "clarify_goal": goal,
                "clarify_attempt_count": state.counters["clarify_attempts"],
                "clarify_question": qs,
                "clarify_request": clarify_request,
                "return_to": state.return_to,
            },
        )
        return state


class PolicyGateNode(BaseNode):
    node_type = "PolicyGate"

    def __init__(self, llm: LLMClient, store: EvidenceStore, project_root: Path):
        self.llm = llm
        self.store = store
        self.project_root = project_root

    def run(self, state: NodeState) -> NodeState:
        state.counters["node_visits"] += 1
        policy_context = str(state.metadata.get("policy_excerpt") or "")
        confirm = _parse_confirm(_get_answer(state, "/policy/confirm_execute"))
        validated_operation = str(state.metadata.get("validated_operation") or "")
        decision = self.llm.policy_gate_check(
            input_text=state.input_text,
            policy_context=policy_context,
            request_kind=str(state.metadata.get("request_kind") or ""),
        )
        requires_confirm = validated_operation.startswith(("POST ", "PUT ", "PATCH ", "DELETE "))
        if state.task_type == "Request" and state.metadata.get("request_kind") == "action" and requires_confirm and confirm is not True:
            decision = {"decision": "block", "reason": "confirm_execute_required"}
        if decision.get("decision") == "block":
            _add_violation(
                state,
                code="V_POLICY_BLOCK",
                source_node="PolicyGate",
                severity=3,
                details={"rule": decision.get("reason", "policy_block")},
                message="Policy gate blocked the request.",
            )

        _append_execution_record(
            state=state,
            store=self.store,
            project_root=self.project_root,
            node="PolicyGate",
            plan=["Evaluate policy guards", "Block or pass"],
            refs={
                "spec_refs": state.metadata.get("spec_refs", []),
                "referenced_packs": state.metadata.get("referenced_packs", []),
                "runbook_refs": ["specs/ops_pack/policy.md#policy-pack-v1"],
            },
            result={
                "status": "blocked" if _has(state, "V_POLICY_BLOCK") else "pass",
                "policy_decision": decision.get("decision", "allow"),
            },
        )
        return state


class ExecuteNode(BaseNode):
    node_type = "Execute"

    def __init__(self, llm: LLMClient, store: EvidenceStore, project_root: Path, executor: OperationExecutor):
        self.llm = llm
        self.store = store
        self.project_root = project_root
        self.executor = executor

    def run(self, state: NodeState) -> NodeState:
        state.counters["node_visits"] += 1
        request_kind = state.metadata.get("request_kind")
        validated_operation = str(state.metadata.get("validated_operation") or "")
        if state.task_type == "Request" and request_kind == "action":
            if not validated_operation:
                _add_violation(
                    state,
                    code="V_CONTRACT_MISMATCH",
                    source_node="Execute",
                    severity=3,
                    details={"reason": "operation_not_validated"},
                    message="Execution requires a validated contract-grounded operation.",
                )
                _append_execution_record(
                    state=state,
                    store=self.store,
                    project_root=self.project_root,
                    node="Execute",
                    plan=["Fail-closed on unresolved action"],
                    refs={"spec_refs": state.metadata.get("spec_refs", []), "referenced_packs": state.metadata.get("referenced_packs", [])},
                    result={"status": "blocked", "reason": "operation_not_validated"},
                )
                return state

        try:
            if state.task_type == "Request" and request_kind == "action":
                execution = self.executor.execute(validated_operation, state)
                state.working_memory["execution_output"] = execution
                state.working_memory["result"] = str(execution.get("summary") or "")
                state.metadata["llm_used"] = False
            else:
                target = state.working_memory.get("target")
                user_text = state.input_text
                if isinstance(target, str) and target.strip():
                    user_text = f"{state.input_text}\nTarget: {target.strip()}"
                state.working_memory["result"] = self.llm.answer(
                    user_text,
                    state.task_type or "Query",
                    spec_context=state.metadata.get("spec_excerpt") if isinstance(state.metadata.get("spec_excerpt"), str) else None,
                )
                state.metadata["llm_used"] = True
        except (OperationExecutionError, LLMRateLimitError, LLMTransientError, Exception) as e:
            state.metadata["llm_used"] = False
            state.metadata["llm_error"] = str(e)
            state.working_memory["result"] = f"[llm_error_fallback] {e}"
            _add_violation(
                state,
                code="V_EXECUTION_ERROR",
                source_node="Execute",
                severity=2,
                details={"reason": "llm_error"},
                message="Execution failed while calling the LLM runtime.",
            )

        _append_execution_record(
            state=state,
            store=self.store,
            project_root=self.project_root,
            node="Execute",
            plan=["Execute operation or answer generation"],
            refs={
                "spec_refs": state.metadata.get("spec_refs", []),
                "referenced_packs": state.metadata.get("referenced_packs", []),
                "contract_refs": ["specs/contract_pack/contract_pack.md#2-runs"],
            },
            result={
                "status": "error" if _has(state, "V_EXECUTION_ERROR") else "ok",
                "operation_name": validated_operation or None,
                "execution_output": state.working_memory.get("execution_output"),
                "resolved_paths": state.working_memory.get("resolved_paths", []),
            },
        )
        return state


class VerifyNode(BaseNode):
    node_type = "Verify"

    def __init__(self, store: EvidenceStore, project_root: Path):
        self.store = store
        self.project_root = project_root

    def run(self, state: NodeState) -> NodeState:
        state.counters["node_visits"] += 1
        if "result" not in state.working_memory:
            _add_violation(
                state,
                code="V_METADATA_INVALID",
                source_node="Verify",
                severity=2,
                details={"missing": "result"},
                message="Verify could not find a result in working memory.",
            )
        _append_execution_record(
            state=state,
            store=self.store,
            project_root=self.project_root,
            node="Verify",
            plan=["Verify execution result completeness"],
            refs={"spec_refs": state.metadata.get("spec_refs", []), "referenced_packs": state.metadata.get("referenced_packs", [])},
            result={"status": "warn" if _has(state, "V_METADATA_INVALID") else "pass"},
        )
        return state


class AuditNode(BaseNode):
    node_type = "Audit"

    def __init__(self, store: EvidenceStore, project_root: Path):
        self.store = store
        self.project_root = project_root

    def run(self, state: NodeState) -> NodeState:
        state.counters["node_visits"] += 1
        _append_execution_record(
            state=state,
            store=self.store,
            project_root=self.project_root,
            node="Audit",
            plan=["Persist audit trail"],
            refs={
                "spec_refs": state.metadata.get("spec_refs", []),
                "referenced_packs": state.metadata.get("referenced_packs", []),
                "contract_refs": ["specs/contract_pack/contract_pack.md#2-runs"],
                "runbook_refs": ["specs/ops_pack/runbooks.md#1-question-runbook"],
            },
            result={"status": "done" if not state.violations else "warn"},
        )
        return state


class Router:
    def choose_next(self, state: NodeState, current: NodeType) -> NodeType:
        if any(v.code in FAIL_CODES for v in state.violations):
            return "Fail"
        if _has(state, "V_AWAITING_USER"):
            return "Done"

        if current == "Clarify":
            if state.working_memory.get("exit_reason") == "reclassify_needed":
                return "Classify"
            return state.return_to or "FeasibilityCheck"

        if (
            _has(state, "V_MISSING_FIELDS")
            or _has(state, "V_AMBIGUOUS_OPERATION")
            or _has(state, "V_CLASSIFICATION_UNCERTAIN")
            or _has(state, "V_CONTRACT_GROUNDING_MISSING")
        ):
            return "Clarify"

        if current == "Intake":
            return "Classify"
        if current == "Classify":
            return "FeasibilityCheck"
        if current == "FeasibilityCheck":
            return "PolicyGate"
        if current == "PolicyGate":
            return "Execute"
        if current == "Execute":
            return "Verify"
        if current == "Verify":
            return "Audit"
        if current == "Audit":
            return "Done"
        return "Done"


class GovernanceRuntime:
    def __init__(
        self,
        store: EvidenceStore,
        project_root: Path,
        llm_cfg: Optional[LLMConfig] = None,
    ) -> None:
        self.store = store
        self.project_root = project_root
        self.router = Router()
        cfg = llm_cfg or LLMConfig()
        self.llm = LLMClient(cfg)
        self.executor = OperationExecutor()
        contract_path = self.project_root / "specs" / "contract_pack" / "contract_pack.md"
        self.contract_catalog = ContractCatalog.from_markdown(contract_path)
        self.nodes: dict[NodeType, BaseNode] = {
            "Intake": IntakeNode(),
            "Classify": ClassifyNode(self.llm, store, project_root, self.contract_catalog),
            "FeasibilityCheck": FeasibilityCheckNode(self.llm, store, project_root, self.contract_catalog),
            "Clarify": ClarifyNode(self.llm, store, project_root),
            "PolicyGate": PolicyGateNode(self.llm, store, project_root),
            "Execute": ExecuteNode(self.llm, store, project_root, self.executor),
            "Verify": VerifyNode(store, project_root),
            "Audit": AuditNode(store, project_root),
        }

    def run_until_done(self, state: NodeState, max_steps: int = 20) -> tuple[NodeState, list[dict[str, Any]], str]:
        trace: list[dict[str, Any]] = []
        current: NodeType = "Intake"
        status = "running"

        if "llm" not in state.metadata:
            state.metadata["llm"] = {
                "provider": self.llm.cfg.provider,
                "model": self.llm.cfg.model,
                "base_url": self.llm.cfg.base_url,
                "external": self.llm.cfg.provider != "stub",
            }

        if "spec_excerpt" not in state.metadata:
            try:
                p = self.project_root / "specs" / "spec_pack" / "spec_pack.md"
                state.metadata["spec_excerpt"] = p.read_text(encoding="utf-8")[:2500]
                state.metadata["specs_used"] = True
            except Exception:
                state.metadata["spec_excerpt"] = ""
                state.metadata["specs_used"] = False
        if "contract_excerpt" not in state.metadata:
            try:
                p = self.project_root / "specs" / "contract_pack" / "contract_pack.md"
                state.metadata["contract_excerpt"] = p.read_text(encoding="utf-8")[:3500]
            except Exception:
                state.metadata["contract_excerpt"] = ""
        state.metadata["contract_catalog_size"] = self.contract_catalog.size
        if "policy_excerpt" not in state.metadata:
            try:
                p1 = self.project_root / "specs" / "ops_pack" / "policy.md"
                p2 = self.project_root / "specs" / "ops_pack" / "ops_pack.md"
                text = p1.read_text(encoding="utf-8")[:1800]
                if p2.exists():
                    text += "\n\n" + p2.read_text(encoding="utf-8")[:1200]
                state.metadata["policy_excerpt"] = text
            except Exception:
                state.metadata["policy_excerpt"] = ""

        for step in range(1, max_steps + 1):
            trace.append({"step": step, "node": current})
            if current in ("Done", "Fail"):
                break
            node = self.nodes.get(current)
            if node is None:
                state.violations.append(Violation(code="V_UNRECOVERABLE", severity=3, details={"reason": "unknown_node"}))
                current = "Fail"
                continue

            state = node.run(state)
            next_node = self.router.choose_next(state, current)
            if next_node == "Done":
                status = "needs_clarification" if _has(state, "V_AWAITING_USER") else "done"
                trace.append({"step": step + 1, "node": "Done"})
                break
            if next_node == "Fail":
                status = "failed"
                trace.append({"step": step + 1, "node": "Fail"})
                break
            if next_node == "Clarify" and current != "Clarify":
                status = "needs_clarification"
            current = next_node

        state.metadata["llm_calls"] = self.llm.calls
        state.metadata["llm_external_calls"] = self.llm.external_calls
        state.metadata["updated_at"] = _now_iso()
        return state, trace, status
